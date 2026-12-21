import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.collection import Collection
from backend.draws import STANDARD_V1, draw
from backend.local import FIXTURE, record_drop, seed


class DrawTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "rolls.sqlite"
        self.store = Collection(self.path)
        seed(self.store)

    def test_recover_from_pre_award_backup_in_different_order(self):
        backup = self.path.with_name("before.sqlite")
        with self.store.connect() as db:
            target = sqlite3.connect(backup)
            try:
                db.backup(target)
            finally:
                target.close()

        def run(store, order):
            packs = {n: record_drop(store, dict(FIXTURE["drop"], sourceId=str(n))) for n in order}
            result = {}
            for n, pack in packs.items():
                opened = store.open_pack("player-a", pack["id"])
                result[n] = opened["copies"][0]["designId"]
                self.assertEqual(opened, store.open_pack("player-a", pack["id"]))
            return packs, result

        packs, expected = run(self.store, range(16))
        restored, actual = run(Collection(backup), reversed(range(16)))
        self.assertNotEqual(packs[0]["id"], restored[0]["id"])
        self.assertGreater(len(set(expected.values())), 1)
        self.assertEqual(expected, actual)

    def test_seed_is_private_stable_and_player_specific(self):
        def seeds():
            with Collection(self.path).connect() as db:
                return dict(db.execute("SELECT playerId,seed FROM draw_seeds"))
        original = seeds()
        self.assertNotEqual(original["player-a"], original["player-b"])
        self.assertEqual(len(original["player-a"]), 32)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.store.connect(write=True) as db:
                db.execute("UPDATE draw_seeds SET seed=randomblob(32)")
        pack = record_drop(self.store, FIXTURE["drop"])
        self.assertNotIn("seed", pack)
        self.assertEqual(original, seeds())

    def test_versioned_vectors(self):
        self.assertEqual([draw(bytes(range(32)), STANDARD_V1, "fixture", str(n), 0)
                          for n in range(5)], ['base-054', 'base-105', 'base-208', 'base-056', 'base-025'])
