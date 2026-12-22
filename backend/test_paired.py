from concurrent.futures import ThreadPoolExecutor
import json
import unittest
from unittest.mock import patch

from backend import paired, test_claims, test_pilot
from backend.collection import Collection
from backend.local import FIXTURE
from backend.recovery import snapshot, verify
from backend.test_league_awards import example


class Paired(unittest.TestCase):
    restart = test_pilot.PilotTests.restart
    link = test_pilot.PilotTests.link
    upload = test_claims.Claims.upload
    decide = test_claims.Claims.decide
    player = test_claims.Claims.player

    def setUp(self):
        from backend.moderation import set_role
        test_pilot.PilotTests.setUp(self)
        self.admin = self.link(111, "Lead")
        self.hero = self.link(222, "Hero")
        set_role(self.store, "Lead", "admin")
        self.event = self.client.post("events", headers=self.admin, json=dict(
            name="Paired", dual=True, closes="2089-12-31T00:00:00Z",
            start=example["event"]["start"], end=example["event"]["end"])).raise_for_status().json()
        self.eventId = self.event["id"]
        for headers in (self.hero, self.admin):
            headers["X-PvM-Event"] = self.eventId
            self.client.post(f"events/{self.eventId}/register", headers=headers,
                             json={"answers": {}}).raise_for_status()
        self.pid = self.player(self.hero)
        timer = patch("backend.events.now", return_value="2090-01-01T10:01:00Z")
        self.clock = timer.start()
        self.addCleanup(timer.stop)
        self.path = self.store.path

    def move(self, src, dst, version, create=True, player=None):
        body = dict(fromTeam=src, toTeam=dst, version=version, create=create,
                    reason="Fixture", start=self.event["start"], end=self.event["end"])
        self.client.post("competition/moves/" + (player or self.pid), headers=self.admin,
                         json=body).raise_for_status()

    def team_rows(self, store):
        with store.connect() as db:
            paired.attach(db, store.path)
            paired.check(db)
            return list(db.execute("""SELECT t.team,c.design,c.id,t.personal,c.slot
                FROM teamdb.receipts t JOIN teamdb.copies c ON c.pack=t.id
                WHERE t.reversedAt IS NULL AND t.team IS NOT NULL ORDER BY t.rowid,c.slot"""))

    def test_racing_manual_approval_and_open(self):
        self.move(None, "Red", 0)
        claim = self.upload().raise_for_status().json()["id"]
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _: self.decide(claim, self.admin).status_code, range(2)))
            self.assertEqual(sorted(codes), [200, 409])
            pack, = self.store.pending(self.pid)
            self.assertEqual(self.store.binder(self.pid)["copies"], [])
            team = self.team_rows(self.store)
            self.assertTrue(team)
            receipts = list(pool.map(lambda _: self.store.open_pack(self.pid, pack["id"]), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        copies = receipts[0]["copies"]
        self.assertEqual([x["designId"] for x in copies], [x["design"] for x in team])
        self.assertTrue({c["id"] for c in copies}.isdisjoint(x["id"] for x in team))
        verify(self.path)

    def test_interrupted_delivery_restart_and_restore(self):
        self.move(None, "Red", 0)
        claim = self.upload().raise_for_status().json()["id"]
        with patch("backend.paired.deliver", side_effect=RuntimeError("power loss")):
            with self.assertRaisesRegex(RuntimeError, "power loss"):
                self.decide(claim, self.admin)
        self.assertEqual(self.client.get("https://pilot.example/healthz").status_code, 503)
        self.assertEqual(len(self.store.pending(self.pid)), 1)
        backup, target = self.root/"backup.sqlite", self.root/"restored.sqlite"
        snapshot(self.path, backup)
        snapshot(backup, target)
        restored = Collection(target)
        live = Collection(self.path)
        self.assertEqual(self.team_rows(restored), self.team_rows(live))
        self.assertTrue(self.team_rows(live))
        self.assertEqual(self.decide(claim, self.admin).status_code, 409)
        self.assertEqual(self.client.get("https://pilot.example/healthz").status_code, 200)
        verify(target)

    def test_persistent_timeline(self):
        with self.store.connect() as db:
            character = db.execute("SELECT id FROM characters WHERE playerId=?", (self.pid,)).fetchone()[0]
        packs, names = {}, {}
        current, version = None, 0
        for step in example["steps"]:
            self.clock.return_value = step["at"]
            if "assign" in step:
                self.move(current, step["assign"], version, version < 2)
                current = step["assign"]
                version += 1
            elif "approve" in step:
                key = step["approve"]
                spec = example["drops"][key]
                drop = dict(FIXTURE["drop"], characterId=character, sourceId=key,
                            occurredAt=spec["earned"], receivedAt=step["at"])
                with patch("backend.paired.draw", return_value=spec["designs"]) as roll:
                    pack = self.store.accept(drop, evidence="fixture", rule="standard-v1")
                    self.assertEqual(roll.call_count, int(key not in packs))
                packs[key] = pack["id"]
                names[pack["id"]] = spec["personal"]
            elif "open" in step:
                self.store.open_pack(self.pid, next(k for k,v in names.items() if v==step["open"]))
            else:
                pack = packs[step["reverse"]]
                result = self.client.post(f"moderation/awards/{pack}/reverse", headers=self.admin,
                                          json={"reason":"Invalid"})
                self.assertIn(result.status_code, (200,409))
            with self.store.connect() as db:
                held = [f"{names[p]}/{slot}" for p,slot in db.execute("""SELECT packId,slot
                    FROM held_cards JOIN active_packs ON packId=id ORDER BY held_cards.sequence""")]
            teams = {team: [] for team in example["teams"]}
            for row in self.team_rows(self.store):
                teams[row["team"]].append(f"t{names[row['personal']][1:]}/{row['slot']}")
            self.assertEqual([[names[p["id"]] for p in self.store.pending(self.pid)],held,
                              *teams.values()], step["expect"])
        verify(self.path)

    def test_spotlight_is_frozen_at_earn_time(self):
        from backend.economy import encounter_reward
        self.move(None, "Red", 0)
        self.clock.return_value = "2090-01-02T00:01:00Z"
        claim = self.upload(encounter="amascut", occurredAt="2090-01-01T23:59:59Z").json()["id"]
        with patch("backend.paired.encounter_reward", wraps=encounter_reward) as draw:
            pack = self.decide(claim, self.admin).raise_for_status().json()["packId"]
            self.assertEqual(draw.call_args.args[2:], ("amascut", 0))
            self.clock.return_value = "2090-01-03T00:00:00Z"
            self.assertEqual(self.decide(claim, self.admin).status_code, 409)
            copies = Collection(self.path).open_pack(self.pid, pack)["copies"]
            self.assertEqual(draw.call_count, 1)
        self.assertEqual([c["designId"] for c in copies], [c["design"] for c in self.team_rows(self.store)])
