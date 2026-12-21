from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.local import FIXTURE, make_app, seed
from backend.standings import event_window


class WebsiteTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "web.sqlite")
        seed(self.store)
        self.event = event_window("League", FIXTURE["drop"]["occurredAt"], "2026-12-22T00:00:00Z")
        self.client = TestClient(make_app(self.store, {"test": "player-a"}, self.event),
                                 base_url="http://localhost")
        self.headers = {"Authorization": "Bearer test"}

    def test_assets_and_scope(self):
        self.assertIn('data-mode="server"', self.client.get("/").text)
        for path in ["site.css", "site.js", "model.js", "ridge.svg", "art.webp"]:
            self.assertEqual(self.client.get("/participant/" + path).status_code, 200)
        self.assertEqual(len(self.client.get("/data/base-set.json").json()["designs"]), 280)
        self.assertEqual(self.client.get("/backend/local.py").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/hiscores").status_code, 401)

    def test_event_rollup(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO teams VALUES('West')")
            db.execute("INSERT INTO players VALUES('c','West')")
            db.execute("INSERT INTO characters VALUES('c','c')")
            for suffix in "abc":
                char = "character-" + suffix if suffix != "c" else "c"
                db.execute("INSERT INTO verified_names VALUES(?,?,0)", (suffix, char))
        def scores():
            return self.client.get("/api/v1/hiscores", headers=self.headers).json()
        def award(suffix, source, stamp):
            pack = self.store.accept(dict(FIXTURE["drop"], characterId="character-" + suffix,
                                                sourceId=source, occurredAt=stamp,
                                                receivedAt="2026-12-23T00:00:00Z"),
                                     evidence="synthetic", rule="fixture-zuk-v1")
            self.store.open_pack("player-" + suffix, pack["id"])
        award("a", "1", self.event["end"])
        self.assertEqual(scores()["players"][0]["standard"], 0)
        for i, suffix in enumerate("aab"):
            award(suffix, str(i+2), self.event["start"])
        board = scores()
        self.assertEqual(board["event"], self.event)
        self.assertEqual([x["position"] for x in board["players"]], [1, 1, 3])
        self.assertEqual([x["standard"] for x in board["teams"]], [1, 0])
        self.assertTrue(board["teams"][0]["mine"])
        with self.assertRaises(ValueError):
            event_window("bad", self.event["end"], self.event["start"])
