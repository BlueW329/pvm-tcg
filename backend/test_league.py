from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.collection import Collection
from backend.economy import DEFAULTS, evaluate, placements, validate
from backend.local import FIXTURE, make_app, seed
from backend.recovery import verify


class Poker(unittest.TestCase):
    def test_floor(self):
        def hand(*nums, previous=None):
            return evaluate([f"base-{n:03}" for n in nums], previous, DEFAULTS)

        royal = hand(1, 5, 9, 13, 17)
        self.assertEqual(royal["score"], [9, 14])
        self.assertEqual(hand(1, 49, 45, 41, 37)["score"], [8, 5])
        self.assertEqual(hand(1, 5, 9, 13, 261)["score"], [9, 14])
        for nums in [(1, 53), (261, 262), (1, 5, 9, 13, 69), (1, 2)]:
            with self.assertRaises(ValueError):
                hand(*nums, previous=royal)
        higher = hand(53, 57, 61, 65, 69, previous=royal)
        self.assertEqual(placements(dict(a=higher, b=royal, c=hand(1)), 4, 1),
                         dict(a=3.5, b=3.5, c=2))

    def test_bad_config(self):
        validate(DEFAULTS)
        with self.assertRaises(ValueError):
            validate(dict(DEFAULTS, hours=0))


class League(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "game.sqlite"
        self.store = Collection(self.path)
        seed(self.store)
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO competition_admins VALUES('player-a')")
            db.execute("""INSERT INTO events VALUES('e','League','2026-01-01T00:00:00Z',
                '2026-01-01T00:00:00Z','2026-01-15T00:00:00Z','[]','player-a','2025')""")
            for t in 'ab':
                db.execute("INSERT INTO event_teams VALUES('e',?)", (t,))
                db.execute("INSERT INTO registrations VALUES('e',?,'[]','2025',?,0)", ('player-'+t,t))
        self.client = TestClient(make_app(self.store, {'a':'player-a','b':'player-b'}),
                                 base_url='http://localhost')
        clock = patch("backend.events.now", return_value="2026-01-01T01:00:00Z")
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        cfg = deepcopy(DEFAULTS)
        cfg["tokens"] = 1
        cfg["bosses"]["amascut"][-1] = 1
        self.call("b", "enable", 403, rules=cfg)
        self.call("a", "enable", rules=cfg)
        self.call("b", "submit", 403)
        for t in "ab":
            self.call("a", "role", player="player-"+t, grant=True)
        self.x, self.y = [self.award(t) for t in "ab"]

    def award(self, t):
        drop = dict(FIXTURE["drop"], characterId="character-"+t, sourceId=t,
                    occurredAt="2026-01-01T00:01:00Z", receivedAt="2026-01-01T00:02:00Z")
        pack = self.store.accept(drop, evidence="fixture", rule="standard-v1", encounter_id="amascut")
        copies = self.store.open_pack("player-"+t, pack["id"])["copies"]
        self.assertEqual(len(copies), 5)
        self.assertEqual(copies, self.store.open_pack("player-"+t, pack["id"])["copies"])
        return copies[0]["id"]

    def call(self, who, action=None, expected=200, **args):
        r = self.client.request("POST" if action else "GET", "/api/v1/league",
            headers={"Authorization":"Bearer "+who, "X-PvM-Event":"e"},
            json={"round":1,"action":action,**args} if action else None)
        self.assertEqual(r.status_code, expected, r.text)
        return r.json()

    def test_round(self):
        self.call("a","submit",ids=[self.x])
        self.assertFalse(self.call("b")["submissions"])
        self.assertIsNone(self.call("b")["hand"])
        self.call("a","offer",409,target="b",ids=[self.x],want="base-001")
        self.clock.return_value = "2026-01-04T00:00:00Z"
        self.assertEqual(self.call("a")["history"][0]["points"], 2)
        self.assertEqual(len(self.call("a")["history"]), 1)
        self.call("a","submit",409,ids=[self.x],round=2)
        self.swap(2)
        self.call("b","submit",409,ids=[self.x],round=2)
        self.clock.return_value = "2026-01-07T00:00:00Z"
        self.call("b","submit",ids=[self.x],round=3)
        verify(self.path)

    def swap(self, number):
        want = next(c["design"] for c in self.call("b")["cards"] if c["id"] == self.y)
        out = self.call("a","offer",ids=[self.x],target="b",want=want,round=number)
        oid = out["offers"][-1]["id"]
        self.call("b","accept",ids=[self.y],offer=oid,round=number)
        self.call("b","accept",409,ids=[self.y],offer=oid,round=number)

    def test_refund_swap_and_restore(self):
        out = self.call("a","offer",ids=[self.x],target="b",want="base-001")
        self.assertEqual(out["tokens"],0)
        self.call("b","reject",offer=out["offers"][0]["id"])
        self.assertEqual(self.call("a")["tokens"],1)
        self.swap(1)
        self.assertEqual(self.call("a")["tokens"],0)
        self.assertEqual(self.call("b")["tokens"],0)
        self.assertEqual(verify(self.path)["copies"],10)

    def test_racing_acceptance(self):
        from concurrent.futures import ThreadPoolExecutor
        want = next(c["design"] for c in self.call("b")["cards"] if c["id"] == self.y)
        out = self.call("a", "offer", ids=[self.x], target="b", want=want)
        body = dict(action="accept", offer=out["offers"][0]["id"], ids=[self.y], round=1)

        def accept(_):
            return self.client.post("/api/v1/league", json=body,
                headers={"Authorization":"Bearer b", "X-PvM-Event":"e"}).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(accept, range(2))), [200, 409])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM trade_swaps").fetchone()[0], 1)

    def test_view_during_writer_projects_changes_until_scheduler_runs(self):
        from backend.settle_league import settle

        self.call("a", "submit", ids=[self.x])
        self.call("b", "submit", ids=[self.y])
        spare = next(c["id"] for c in self.call("a")["cards"] if c["id"] != self.x)
        self.call("a", "offer", ids=[spare], target="b", want="base-001")
        with self.store.connect(write=True) as db:
            db.execute("DELETE FROM league_roles WHERE player='player-b'")
        self.clock.return_value = "2026-01-04T00:00:00Z"

        # A concurrent BEGIN IMMEDIATE would block if the endpoint requested a writer.
        with self.store.connect(write=True) as db:
            view = self.call("a")
            self.assertEqual(self.call("a"), view)
            self.assertEqual([h["team"] for h in view["history"]], ["a"])
            self.assertEqual(view["offers"][0]["status"], "expired")
            self.assertEqual(db.execute("SELECT count(*) FROM league_hands WHERE points IS NULL").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT status FROM league_offers").fetchone()[0], "open")

        self.assertEqual(settle(self.store), 1)
        self.assertEqual(settle(self.store), 0)
        self.assertEqual(self.call("a"), view)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM league_hands").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT status FROM league_offers").fetchone()[0], "expired")

    def test_role_change_settles_before_revocation(self):
        self.call("b", "submit", ids=[self.y])
        self.clock.return_value = "2026-01-04T00:00:00Z"
        self.call("a", "role", player="player-b", grant=False)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT points FROM league_hands").fetchone()[0], 2)

    def move_b(self, source, target, version):
        response = self.client.post("/api/v1/competition/moves/player-b",
            headers={"Authorization": "Bearer a", "X-PvM-Event": "e"},
            json=dict(fromTeam=source, toTeam=target, version=version, reason="Rebalance",
                      start="2026-01-01T00:00:00Z", end="2026-01-15T00:00:00Z"))
        self.assertEqual(response.status_code, 200, response.text)

    def test_transfer_keeps_old_cards_personal_and_uses_earn_time(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Hero B','character-b',0)")
            db.execute("INSERT INTO verified_names VALUES('Hero A','character-a',0)")

        def award(source, stamp):
            drop = dict(FIXTURE["drop"], characterId="character-b", sourceId=source,
                        occurredAt=stamp, receivedAt=stamp)
            with patch("backend.league.reward", return_value=["base-001"] * 3):
                return self.store.accept(drop, evidence="fixture", rule="standard-v1",
                                         encounter_id="amascut")["id"]

        def get(path):
            return self.client.get("/api/v1/" + path, headers={
                "Authorization": "Bearer b", "X-PvM-Event": "e"}).raise_for_status().json()

        def ids(path):
            return {c["id"] for c in get(path)["copies"]}

        old = ids("binder")
        stamp = self.clock.return_value
        pending = award("pending", stamp)
        self.move_b("b", "a", 0)
        delayed = award("late", "2026-01-01T00:30:00Z")
        for pack in (pending, delayed):
            old.update(c["id"] for c in self.store.open_pack("player-b", pack)["copies"])
        self.assertEqual(ids("binder"), old)
        self.assertTrue(old.isdisjoint(ids("team/binder")))
        self.assertTrue(old.isdisjoint(c["id"] for c in self.call("a")["cards"]))
        self.call("a", "submit", 409, ids=[self.y])
        self.call("a", "offer", 409, target="b", ids=[self.y], want="base-001")
        board = get("hiscores")
        self.assertEqual(board["teams"][0]["standard"], self.store.binder("player-a")["standardDesigns"])
        self.assertEqual(next(p for p in board["players"] if p["mine"])["standard"],
                         self.store.binder("player-b")["standardDesigns"])
        self.assertTrue(all(p["team"] is None for p in board["recentPulls"] if p["collector"] == "Hero B"))

        # Two operations in the same second still have a definite commit order.
        fresh = self.store.open_pack("player-b", award("fresh", stamp))["copies"]
        new_ids = {c["id"] for c in fresh}
        self.assertEqual(ids("team/binder") & ids("binder"), new_ids)
        self.call("a", "submit", ids=[fresh[0]["id"]])
        self.move_b("a", "b", 1)
        self.assertFalse(ids("team/binder"))
        self.assertIsNone(self.call("a")["hand"])
        self.assertEqual(ids("binder"), old | new_ids)
        self.call("b", "reforge", 422, recipe="targeted", ids=list(new_ids))

        # A newly received trade counts even if the original pack was older.
        self.call("a", "role", player="player-b", grant=True)
        payment = self.store.open_pack("player-b", award("payment", stamp))["copies"][0]["id"]
        offer = self.call("a", "offer", target="b", ids=[self.x], want="base-001")["offers"][0]
        self.call("b", "accept", ids=[payment], offer=offer["id"])
        self.assertIn(self.x, ids("team/binder"))
        self.call("b", "submit", ids=[self.x])
        verify(self.path)

    def test_upgrade_uses_existing_transfer_history(self):
        from backend.collection import MIGRATIONS
        path = self.path.with_name("before-transfer-cutoffs.sqlite")
        with patch("backend.collection.MIGRATIONS", MIGRATIONS[:14]):
            old = Collection(path)
            seed(old)
            with old.connect(write=True) as db:
                db.execute("INSERT INTO teams VALUES('other')")
                db.execute("UPDATE players SET teamId='other' WHERE id='player-b'")
                db.execute("""INSERT INTO team_moves(starts,ends,playerId,actor,fromTeam,toTeam,reason,created)
                    VALUES('2026','2027','player-b','player-a','test-team','other','Move','2026-01-02T00:00:00Z')""")
            packs = []
            for day in ("01", "03"):
                stamp = f"2026-01-{day}T00:00:00Z"
                drop = dict(FIXTURE["drop"], sourceId=day, characterId="character-b",
                            occurredAt=stamp, receivedAt=stamp)
                packs.append(old.accept(drop, evidence="fixture", rule="standard-v1")["id"])
        upgraded = Collection(path)
        for pack in packs:
            upgraded.open_pack("player-b", pack)
        self.assertEqual(len(upgraded.binder("player-b")["copies"]), 2)
        self.assertEqual([c["packId"] for c in upgraded.binder("player-b", team=True)["copies"]], packs[1:])
        verify(path)

    def test_move_preserves_closed_round_before_scheduler_runs(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Hero B','character-b',0)")
        self.call("b", "submit", ids=[self.y])
        self.clock.return_value = "2026-01-04T00:00:00Z"
        history = self.call("a")["history"]
        self.assertEqual(history[0]["points"], 2)
        self.move_b("b", "a", 0)
        self.assertEqual(self.call("a")["history"], history)

    def test_returning_to_team_does_not_restore_old_hand_or_grant(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Hero B','character-b',0)")
        self.call("b", "submit", ids=[self.y])
        self.move_b("b", "a", 0)
        self.move_b("a", "b", 1)
        state = self.call("b")
        self.assertIsNone(state["hand"])
        self.assertFalse(state["captain"])

    def test_reversal_preserves_closed_round_before_scheduler_runs(self):
        self.call("b", "submit", ids=[self.y])
        self.clock.return_value = "2026-01-04T00:00:00Z"
        pack = self.store.binder("player-b")["copies"][0]["packId"]
        response = self.client.post(f"/api/v1/moderation/awards/{pack}/reverse",
            headers={"Authorization": "Bearer a", "X-PvM-Event": "e"}, json={"reason": "Correction"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([h["points"] for h in self.call("a")["history"]], [2])

    def test_disqualification_preserves_scores_and_revokes_event_admin_access(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Hero B','character-b',0)")
            db.execute("INSERT INTO competition_admins VALUES('player-b')")
        self.call("b", "submit", ids=[self.y])
        self.clock.return_value = "2026-01-04T00:00:00Z"
        response = self.client.post("/api/v1/competition/bans/player-b",
            headers={"Authorization": "Bearer a", "X-PvM-Event": "e"}, json={"reason": "Correction"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([h["points"] for h in self.call("a")["history"]], [2])
        self.call("b", expected=403)
        self.call("b", "role", 403, player="player-a", grant=False)

    def test_final_settlement(self):
        from backend.settle_league import settle
        self.clock.return_value = "2026-01-14T03:00:00Z"
        self.call("a", "submit", ids=[self.x], round=5)
        self.clock.return_value = "2026-01-15T00:00:00Z"
        self.assertEqual(settle(self.store), 1)
        self.assertEqual(settle(self.store), 0)
        self.assertEqual(len(self.call("b")["history"]), 1)
        self.call("a", "submit", 409, ids=[self.x], round=5)

    def test_expiry_and_stale_submission(self):
        self.call("a", "offer", ids=[self.x], target="b", want="base-001")
        self.clock.return_value = "2026-01-04T00:00:00Z"
        self.call("a", "submit", 409, ids=[self.x])
        out = self.call("a")
        self.assertEqual(out["tokens"], 4)
        self.assertEqual(out["offers"][0]["status"], "expired")
        self.call("a", "submit", ids=[self.x], round=2)

    def test_revocation_and_withdrawal(self):
        self.call("b", "submit", ids=[self.y])
        self.assertIsNone(self.call("b", "withdraw")["hand"])
        self.call("b", "submit", ids=[self.y])
        self.call("a", "role", player="player-b", grant=False)
        self.assertIsNone(self.call("b")["hand"])
        self.call("b", "submit", 403, ids=[self.y])


class Simulation(unittest.TestCase):
    def test_repeatable(self):
        from backend.simulate_league import simulate
        config = dict(seed=23, teams=3, packs=10, days=4, spread=0)
        result = simulate(**config)
        self.assertEqual(result, simulate(**config))
        self.assertEqual(result["perEvent"]["packs"], 120)
        self.assertEqual(result["rounds"], 2)
