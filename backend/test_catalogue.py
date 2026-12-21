from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from fastapi.testclient import TestClient

from backend.catalogue import install, map_item, resolve
from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed


class CatalogueTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name) / "cards.sqlite")
        seed(self.store)

    def test_identity_and_shared_encounter(self):
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM card_designs").fetchone()[0], 280)
            self.assertEqual(resolve(db, 209, "Dragon")["design_id"], "base-209")
            self.assertEqual(resolve(db, 1, "dragon")["design_id"], "base-209")
            self.assertEqual(resolve(db, 15, "Prismatic")["design_id"], "base-275")
            self.assertEqual({r[0] for r in db.execute(
                "SELECT encounter_id FROM design_encounters WHERE design_id='base-275'")},
                {"yakamaru","beastmaster-durzag"})
            with self.assertRaises(ValueError):
                resolve(db, 209, "Steel")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_remap_only_affects_future_awards(self):
        self.assertEqual(map_item(self.store, "1234", 2, "Prismatic"), "base-262")
        drop = dict(FIXTURE["drop"], itemId="1234")
        first = record_drop(self.store, drop, event="Test league")
        map_item(self.store, "1234", 1, "Dragon")
        self.assertEqual(record_drop(self.store, drop), first)
        second = record_drop(self.store, dict(drop, sourceId="another"))
        fresh = Collection(self.store.path)
        a,b = [fresh.open_pack("player-a", p["id"])["copies"][0] for p in (first,second)]
        self.assertEqual((a["designId"],b["designId"]), ("base-262","base-209"))
        self.assertEqual(a["event"], "Test league")
        self.assertEqual(a["obtainedAt"], a["openedAt"])
        self.assertEqual(a["source"], "Araxxi")
        self.assertEqual(fresh.binder("player-a")["jokerDesigns"], 1)
        with self.assertRaises(ValueError):
            record_drop(self.store, dict(drop, sourceId="unknown", itemId="999"))

    def test_one_asset_per_design_and_no_ownership_import(self):
        path = self.store.path.with_suffix(".json")
        image = 'data:image/png;base64,AA=='
        design = dict(format="pvm-design-1", designId="base-209", frame="Dragon", layout="window",
                      fields=dict(rank="Ace",suit="Spades",number="209/260",flavour="Test"),
                      front=image,back=image,thumb=image)
        path.write_text(json.dumps(design))
        for _ in range(2):
            self.assertEqual(install(self.store,path),"base-209")
        client = TestClient(make_app(self.store, {}),base_url='http://localhost')
        self.assertTrue(client.get('/data/base-set.json').json()['designs']['base-209']['installed'])
        self.assertEqual(client.get('/data/designs/base-209/thumb').content,b'\0')
        self.assertEqual(self.store.binder("player-a")["copies"], [])
        design["fields"]["collector"]="Forged"
        path.write_text(json.dumps(design))
        with self.assertRaises(ValueError):
            install(self.store,path)

        with Collection(self.store.path).connect() as db:
            self.assertEqual(resolve(db,1,"Dragon")["flavour"], "Test")
