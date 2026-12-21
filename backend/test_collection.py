import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed


class CollectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "collection.sqlite"
        self.store = Collection(self.path)
        seed(self.store)
        self.drop = FIXTURE["drop"]
        self.tokens = {"aaa": "player-a", "bbb": "player-b"}
        self.client = TestClient(make_app(self.store, self.tokens), base_url="http://localhost")
        self.a = {"Authorization": "Bearer aaa"}
        self.b = {"Authorization": "Bearer bbb"}

    def get(self, route, headers=None):
        response = self.client.get("/api/v1/" + route, headers=headers or self.a)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_collection_and_restart(self):
        pack = record_drop(self.store, self.drop)
        self.assertEqual(record_drop(self.store, self.drop), pack)
        self.assertEqual(self.get("packs"), [pack])
        self.assertEqual(self.get("packs", self.b), [])
        self.assertEqual(self.get("binder")["copies"], [])
        url = "/api/v1/packs/" + pack["id"] + "/open"
        self.assertEqual(self.client.post(url, headers=self.b).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 401)
        self.assertEqual(self.client.post(url, headers=self.a,
                         json={"ownerId": "player-b", "designId": "base-280"}).status_code, 422)
        self.assertEqual(self.get("packs"), [pack])
        opened = self.client.post(url, headers=self.a).json()
        self.assertEqual(opened["pack"]["state"], "opened")
        self.assertEqual(self.get("packs"), [])
        self.assertEqual(len(opened["copies"]), 1)
        card = opened["copies"][0]
        self.assertEqual(card["ownerId"], "player-a")
        self.assertEqual(card["designId"], FIXTURE["design"]["id"])
        self.assertEqual(card["packId"], pack["id"])
        self.assertEqual(self.get("binder", self.b)["copies"], [])
        self.assertEqual(self.get("binder")["copies"], [card])
        self.assertEqual(self.get("team/binder", self.b), self.get("binder"))
        fresh = Collection(self.path)
        seed(fresh)
        self.assertEqual(record_drop(fresh, self.drop), opened["pack"])
        self.assertEqual(fresh.open_pack("player-a", pack["id"]), opened)
        self.assertEqual(self.get("team/binder")["copies"], [card])
        second = record_drop(fresh, dict(self.drop, sourceId="drop-02"))
        fresh.open_pack("player-a", second["id"])
        binder = self.get("binder")
        self.assertEqual(len({c["id"] for c in binder["copies"]}), 2)
        self.assertEqual((binder["standardDesigns"], binder["jokerDesigns"]), (1, 0))

    def test_racing_ingest_and_open(self):
        def race(operation):
            barrier = Barrier(4)
            def run(_):
                barrier.wait(timeout=5)
                return operation()
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(run, range(4)))
            self.assertEqual(results, [results[0]] * 4)
            return results[0]

        pack = race(lambda: record_drop(self.store, self.drop))
        self.assertEqual(self.get("packs"), [pack])
        result = race(lambda: self.store.open_pack("player-a", pack["id"]))
        self.assertEqual(len(result["copies"]), 1)
        self.assertEqual(self.get("team/binder")["copies"], result["copies"])

    def test_failure_rolls_back(self):
        pack = record_drop(self.store, self.drop)
        with self.store.connect() as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON copies BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.open_pack("player-a", pack["id"])
        self.assertEqual(self.get("packs"), [pack])
        self.assertEqual(self.get("binder")["copies"], [])

    def test_identity_conflict_and_invalid_input(self):
        pack = record_drop(self.store, self.drop)
        self.assertEqual(record_drop(self.store, dict(self.drop, receivedAt="2026-12-22T00:00:00Z")), pack)
        for changes in (dict(characterId="unknown"), dict(source="web"),
                        dict(ownerId="player-b"), dict(quantity=0), dict(quantity=2),
                        dict(occurredAt="yesterday")):
            with self.assertRaises(ValueError):
                record_drop(self.store, dict(self.drop, **changes))
        self.assertEqual(self.get("packs"), [pack])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT receivedAt FROM drops").fetchall()[0][0],
                             self.drop["receivedAt"])

    def test_team_combines_both_owners_and_excludes_other_teams(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO teams VALUES('other')")
            db.execute("INSERT INTO players VALUES('outsider','other')")
        for suffix in ("a", "b"):
            drop = dict(self.drop, characterId="character-" + suffix, sourceId="drop-" + suffix)
            pack = record_drop(self.store, drop)
            self.store.open_pack("player-" + suffix, pack["id"])
        team = self.get("team/binder")
        self.assertEqual(team["copies"], self.get("binder")["copies"] + self.get("binder", self.b)["copies"])
        self.assertEqual(team["standardDesigns"], 1)
        self.assertEqual(self.store.binder("outsider", team=True)["copies"], [])

    def test_no_public_intake(self):
        self.assertEqual(self.client.post("/api/v1/drops", json=self.drop).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/binder").status_code, 401)
