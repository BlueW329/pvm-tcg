from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.competition import trade
from backend.local import FIXTURE, make_app, seed
from backend.standings import event_window


class WebsiteTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "web.sqlite")
        seed(self.store)
        self.event = event_window("League", FIXTURE["drop"]["occurredAt"], "2026-12-22T00:00:00Z")
        self.client = TestClient(make_app(self.store, {"test": "player-a", "other": "player-b"}, self.event),
                                 base_url="http://localhost")
        self.headers = {"Authorization": "Bearer test"}
        self.other_headers = {"Authorization": "Bearer other"}

    def test_assets_and_scope(self):
        self.assertIn('data-mode="server"', self.client.get("/").text)
        for path in [
            "site.css", "crest.svg", "model.js", "preview.js", "finishes.js", "navigation.js", "binder.js", "inspect.js",
            "emporium.css", "goblin-art.js", "emporium.js", "league.js", "reforge.js",
            "packs.js", "hiscores.js", "admin.js", "events.js", "claims.js",
            "drop-admin.js", "site.js", "ridge.svg", "art.webp",
        ]:
            self.assertEqual(self.client.get("/participant/" + path).status_code, 200, path)
        self.assertEqual(self.client.get("/renderer/cinzel.woff2").status_code, 200)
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
        def scores(headers=None):
            return self.client.get("/api/v1/hiscores", headers=headers or self.headers).json()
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
        self.assertEqual(board["teams"][0]["bosses"], 1)
        self.assertEqual(board["teams"][0]["tiers"], {"Dragon": 1})
        self.assertTrue(board["teams"][0]["mine"])
        self.assertEqual(len(board["recentPulls"]), 3)
        self.assertEqual(board["recentPulls"][0]["material"], "Dragon")
        with self.assertRaises(ValueError):
            event_window("bad", self.event["end"], self.event["start"])

    def test_hiscores_viewer_presence_expires_after_ten_minutes(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Noir','character-a',0)")
            db.execute("INSERT INTO verified_names VALUES('Ember','character-b',0)")
        with patch("backend.standings.viewer_clock", return_value=1000.0):
            first = self.client.get("/api/v1/hiscores", headers=self.headers).json()
            self.assertEqual([v["name"] for v in first["viewers"]], ["Noir"])
            self.assertTrue(first["viewers"][0]["mine"])
        with patch("backend.standings.viewer_clock", return_value=1120.0):
            both = self.client.get("/api/v1/hiscores", headers=self.other_headers).json()
            self.assertEqual([v["name"] for v in both["viewers"]], ["Ember", "Noir"])
            self.assertEqual([v["secondsAgo"] for v in both["viewers"]], [0, 120])
        with patch("backend.standings.viewer_clock", return_value=1605.0):
            expired = self.client.get("/api/v1/hiscores", headers=self.other_headers).json()
            self.assertEqual([v["name"] for v in expired["viewers"]], ["Ember"])

    def test_recent_pulls_preserve_original_collector_after_trade(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO verified_names VALUES('Noir','character-a',0)")
            db.execute("INSERT INTO verified_names VALUES('Ember','character-b',0)")
            db.execute("INSERT INTO item_designs VALUES('item-1','base-001')")
            db.execute("INSERT INTO item_designs VALUES('item-2','base-209')")
        pack_a = self.store.accept(
            dict(FIXTURE["drop"], characterId="character-a", sourceId="pull-a",
                 itemId="item-1", occurredAt=self.event["start"]),
            evidence="synthetic", rule="mapped-v1"
        )
        pack_b = self.store.accept(
            dict(FIXTURE["drop"], characterId="character-b", sourceId="pull-b",
                 itemId="item-2", occurredAt=self.event["start"]),
            evidence="synthetic", rule="mapped-v1"
        )
        copy_a = self.store.open_pack("player-a", pack_a["id"])["copies"][0]["id"]
        copy_b = self.store.open_pack("player-b", pack_b["id"])["copies"][0]["id"]
        trade(self.store, self.event, "player-a", copy_a, "player-b", copy_b)
        pulls = self.client.get("/api/v1/hiscores", headers=self.headers).json()["recentPulls"]
        by_number = {p["number"]: p["collector"] for p in pulls}
        self.assertEqual(by_number[1], "Noir")
        self.assertEqual(by_number[209], "Ember")
