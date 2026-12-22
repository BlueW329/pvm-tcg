import json
import tempfile
import unittest
from pathlib import Path

from backend.collection import Collection
from backend.health import health
from backend.local import FIXTURE, seed
from backend.tracker import Tracker


class HealthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "pilot.sqlite"
        self.feed = self.db.with_suffix(".json")
        self.store = Collection(self.db)
        seed(self.store)
        self.tracker = Tracker(self.store, self.feed)

    def test_idle_then_missing_recovered_and_overdue(self):
        self.assertEqual(health(self.db)["status"], "idle")
        row = dict(FIXTURE["drop"], seq=1)
        self.feed.write_text(json.dumps({"character-a":dict(through=2,records=[row])}))
        self.assertEqual(health(self.db, self.feed)["unchecked"], 1)
        self.tracker.poll(now=100)
        bad = health(self.db, self.feed, now=200)
        self.assertEqual((bad["status"],bad["missing"],bad["pendingPacks"]), ("attention",1,1))
        self.assertNotIn("character-a", json.dumps(bad))
        self.feed.write_text(json.dumps({"character-a":dict(through=2,records=[
            row, dict(row,seq=2,sourceId="late")])}))
        self.tracker.poll(now=400)
        self.assertEqual(health(self.db, self.feed, now=401)["status"], "ok")
        self.assertEqual(health(self.db, now=14859)["overdue"], 0)
        self.assertEqual(health(self.db, now=14861)["overdue"], 1)
        self.assertEqual(len(self.store.pending("player-a")), 2)

    def test_broken_feed_and_unknown_characters(self):
        self.assertEqual(health(self.db, self.feed)["status"], "attention")
        self.feed.write_text('{"unknown": {"through": 0, "records": []}}')
        self.assertEqual(health(self.db, self.feed)["unlinked"], 1)
        self.feed.write_text('{"character-a":{"through":0,"records":[]}}')
        self.tracker.poll(now=100)
        self.feed.write_text('{"character-b":{"through":0,"records":[]}}')
        self.assertEqual(health(self.db, self.feed, now=101)["absent"], 1)
        self.feed.write_text('{')
        self.tracker.sync("player-a", now=102)
        self.assertEqual(health(self.db, now=103)["issues"], 1)

    def test_missing_database_is_never_created(self):
        missing = self.db.with_name("absent.sqlite")
        with self.assertRaises(FileNotFoundError):
            health(missing)
        self.assertFalse(missing.exists())
