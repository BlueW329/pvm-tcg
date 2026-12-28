"""Synthetic configurations deliberately differ from private event settings."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from random import Random
from unittest import TestCase
from unittest.mock import patch

from backend import discovery as d, test_paired
from backend.economy import FACES, JOKERS, SET, STANDARD


def synthetic():
    with patch.dict(os.environ, PVM_DISCOVERY_RULES=""):
        rules = d.initial()
    rules["rotation"] = [["tzkal-zuk"], ["barrows"]]
    pool = rules["bosses"]["tzkal-zuk"]
    pool.update(overflow=True, ranks=[3])
    rules["materials"]["spotlight"] = [0, 0, 0, 0, 10000]
    rules["bosses"][d.EXTRA].update(chances=[1., 0.], replacement=[1]+[0]*12)
    return d.Settings.model_validate(rules).model_dump()


class Engine(TestCase):
    def test_every_promotion_and_ordinary_slots(self):
        rules = synthetic()
        for tier in range(5):
            rules["materials"]["spotlight"] = [10000 * int(i == tier) for i in range(5)]
            ordinary, _ = d.reward(Random(5), rules, "barrows", 0, 1, [])
            boosted, _ = d.reward(Random(5), rules, "barrows", 1, 1, [])
            self.assertEqual(len(ordinary), 3)
            self.assertEqual(ordinary, boosted[:3])
            self.assertFalse(set(ordinary).intersection(JOKERS))
            self.assertEqual(FACES[boosted[3]][2], tier+1)

    def test_both_owners_and_final_tier(self):
        rules = synthetic()
        rules["materials"]["spotlight"] = [10000, 0, 0, 0, 0]
        rules["materials"]["high"] = [10000, 0, 0, 0, 0]
        for pair in [[0,0], [4,0], [0,4], [4,4]]:
            cards, paths = d.reward(Random(4), rules, "tzkal-zuk", 0, 1, [pair, [4,4]])
            self.assertEqual(paths[:3], ["overflow" if pair == [4,4] else "native"]*3)
            self.assertEqual(paths[3], "overflow")
            self.assertEqual([FACES[k][2] for k in cards], [0,0,0,1])
        rules["stray"][0] = 1
        self.assertEqual(d.reward(Random(4), rules, "tzkal-zuk", 0, 1, [[0,0]]*5)[1],
                         ["stray"]*3 + ["native"])

    def test_simulator_tracks_independent_progress(self):
        from backend.simulate_league import simulate
        with patch("backend.discovery.initial", return_value=synthetic()):
            data = simulate(discovery_mode=True, teams=2, days=2, packs=5, spread=0,
                            preferences={"tzkal-zuk": 1}, trading=False)
        self.assertEqual(data["naturalJokerShare"], 1)
        self.assertEqual(data["perEvent"]["cards"], 70)

    def test_invalid_config(self):
        for changes in (dict(stray=[2]*5), dict(rotation=[[]]), dict(version="unknown"),
                        dict(materials={}), dict(bosses={})):
            with self.assertRaises(ValueError):
                d.Settings.model_validate(synthetic() | changes)


class Awards(TestCase):
    restart = test_paired.Paired.restart
    link = test_paired.Paired.link
    upload = test_paired.Paired.upload
    decide = test_paired.Paired.decide
    player = test_paired.Paired.player
    move = test_paired.Paired.move
    team_rows = test_paired.Paired.team_rows

    def setUp(self):
        self.rules = synthetic()
        with patch("backend.discovery.initial", return_value=self.rules):
            test_paired.Paired.setUp(self)
        self.move(None, "Red", 0)

    def earn(self, **kw):
        key = self.upload(**kw).raise_for_status().json()["id"]
        return self.decide(key, self.admin, acknowledge=True).raise_for_status().json()["packId"]

    def audit(self):
        with self.store.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM discovery_draws ORDER BY sequence")]

    def test_private_settings_and_delayed_revision(self):
        path = self.root / "private.json"
        endpoint = "events/" + self.eventId + "/reward-revisions"
        when = "2090-01-01T11:00:00Z"
        body = dict(effective=when, reason="Rehearsal")
        self.rules["materials"]["spotlight"] = [10000,0,0,0,0]
        path.write_text(json.dumps(self.rules))
        with patch.dict(os.environ, PVM_DISCOVERY_RULES=str(path)):
            self.assertEqual(self.client.post(endpoint, headers=self.hero, json=body).status_code, 403)
            self.assertEqual(self.client.post(endpoint, headers=self.admin, json=dict(body,
                effective=self.event["start"])).status_code, 422)
            self.assertEqual(self.client.post(endpoint, headers=self.admin, json=body).status_code, 201)
            path.unlink()
        self.clock.return_value = "2090-01-02T12:00:00Z"
        for ts, tier in [(when, 1), (self.event["start"], 5)]:
            pack = self.earn(occurredAt=ts)
            pending_entry = next(p for p in self.client.get("packs", headers=self.hero).raise_for_status().json()
                                 if p["id"] == pack)
            self.assertEqual(pending_entry["count"], 4)
            self.assertTrue(pending_entry["spotlight"])
            self.assertEqual(pending_entry["eventId"], self.eventId)
            opened = self.store.open_pack(self.pid, pack)
            self.assertEqual(opened["pack"]["count"], 4)
            self.assertTrue(opened["pack"]["spotlight"])
            self.assertEqual(opened, self.store.open_pack(self.pid, pack))
            copies = opened["copies"]
            self.assertEqual(len(copies), 4)
            actual = 5 if copies[3].get("sealed") else FACES[copies[3]["designId"]][2]
            self.assertEqual(actual, tier)
        ordinary_pack = self.earn(encounter="barrows", occurredAt=self.event["start"])
        ordinary_pending = next(p for p in self.client.get("packs", headers=self.hero).raise_for_status().json()
                                if p["id"] == ordinary_pack)
        self.assertEqual(ordinary_pending["count"], 3)
        self.assertNotIn("spotlight", ordinary_pending)
        self.assertEqual(ordinary_pending["eventId"], self.eventId)
        with self.store.connect() as db:
            from backend import paired
            paired.attach(db, self.store.path)
            self.assertEqual(db.execute("PRAGMA teamdb.journal_mode").fetchone()[0].lower(), "wal")
        self.assertEqual([a["revision"] for a in self.audit()], [1,0,0])
        self.assertEqual(len(self.team_rows(self.store)), 11)
        for url in ("events", "claims", "packs", "team/binder", "binder"):
            result = self.client.get(url, headers=self.hero).raise_for_status()
            for field in ('"chances"', '"stray"', '"paths"', '"replacement"', '"pairedRules"'):
                self.assertNotIn(field, result.text)

    def test_unopened_progress_and_reversal(self):
        designs = [STANDARD[3,s,0] for s in SET["suits"]]
        with patch("backend.discovery.reward", return_value=(designs, ["native"]*4)):
            first = self.earn()
        self.earn()
        self.assertEqual(json.loads(self.audit()[1]["details"])["counts"][0], [4,4])
        self.client.post("moderation/awards/"+first+"/reverse", headers=self.admin,
                         json={"reason":"Invalid"}).raise_for_status()
        self.earn()
        self.assertLess(json.loads(self.audit()[2]["details"])["counts"][0][0], 4)
        self.assertEqual([a["ordinal"] for a in self.audit()], [1,2,3])

    def test_special_counter_race_and_move(self):
        self.assertEqual(self.upload(encounter=d.EXTRA, item="Wrong").status_code, 422)
        args = dict(encounter=d.EXTRA, item="Numbing root", quantity=8)
        keys = [self.upload(**args).raise_for_status().json()["id"] for _ in range(2)]
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda key: self.decide(key, self.admin, acknowledge=True).raise_for_status(), keys))
        self.assertEqual(len(self.team_rows(self.store)), 6)
        self.assertEqual(self.decide(keys[0], self.admin).status_code, 409)
        self.move("Red", "Blue", 1)
        self.earn(**args)
        rows = self.audit()
        self.assertEqual([row["ordinal"] for row in rows], [1,2,3])
        self.assertEqual([json.loads(r["details"])["paths"].count("replacement") for r in rows], [1,0,0])
        self.assertFalse(self.team_rows(self.store))  # Late pre-transfer award stays personal.
