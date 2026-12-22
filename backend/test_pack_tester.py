import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.local import make_app, seed


class PackTesterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "packs.sqlite")
        seed(self.store)
        self.tokens = {"aaa":"player-a", "bbb":"player-b"}
        self.auth = {"Authorization":"Bearer aaa"}
        self.url = "/api/v1/test-packs/" + str(uuid4())
        self.client = TestClient(make_app(self.store, self.tokens, test_packs=True), base_url="http://localhost")

    def test_persistent_mixed_batch(self):
        def spawn(_):
            response = self.client.post(self.url, headers=self.auth)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()
        with ThreadPoolExecutor(max_workers=2) as pool:
            batches = list(pool.map(spawn, range(2)))
        self.assertEqual(*batches)
        packs = self.store.pending("player-a")
        self.assertEqual(len(packs), 10)
        self.assertFalse(self.store.pending("player-b"))
        self.assertFalse(self.store.binder("player-a")["copies"])
        self.assertCountEqual([p["testTier"] for p in packs],
                              ["Bronze","Steel","Mithril","Rune"]*2+["Dragon","Prismatic"])
        with self.assertRaises(LookupError):
            self.store.open_pack("player-b", packs[0]["id"])
        # Turn off issuance and restart before opening.
        store = Collection(self.store.path)
        client = TestClient(make_app(store, self.tokens), base_url="http://localhost")
        for pack in packs:
            path = "/api/v1/packs/" + pack["id"] + "/open"
            opened = client.post(path, headers=self.auth).json()
            self.assertEqual(opened, client.post(path, headers=self.auth).json())
            card, = opened["copies"]
            self.assertIn("admin", card["source"])
            self.assertEqual(card["earnedAt"], pack["earnedAt"])
            self.assertEqual(card["obtainedAt"], opened["pack"]["openedAt"])
            with store.connect() as db:
                row = db.execute("SELECT material FROM card_designs WHERE design_id=?", (card["designId"],)).fetchone()
                self.assertEqual(row[0], pack["testTier"])
                self.assertEqual(db.execute("SELECT source FROM drops WHERE sourceId=?",
                                            (pack["sourceIds"][0],)).fetchone()[0], card["source"])
        self.assertEqual(spawn(0), batches[0])
        self.assertFalse(store.pending("player-a"))
        personal = Collection(self.store.path).binder("player-a")
        self.assertEqual(personal, store.binder("player-b", team=True))
        self.assertEqual((personal["standardDesigns"],personal["jokerDesigns"]), (9,1))
        score = client.get("/api/v1/hiscores", headers=self.auth).json()["players"][0]
        self.assertEqual((score["standard"],score["joker"]), (9,1))
        self.client.post("/api/v1/test-packs/"+str(uuid4()), headers=self.auth)
        self.assertEqual(len(store.pending("player-a")), 10)

    def test_opt_in_and_no_client_reward_fields(self):
        off = TestClient(make_app(self.store, self.tokens), base_url="http://localhost")
        self.assertEqual(off.post(self.url, headers=self.auth).status_code, 404)
        self.assertEqual(self.client.post(self.url).status_code, 401)
        self.assertEqual(self.client.post(self.url, headers=self.auth, json={"owner":"player-b"}).status_code, 422)
        self.assertFalse(self.store.pending("player-a"))
