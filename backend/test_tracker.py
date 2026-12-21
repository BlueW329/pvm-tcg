import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.local import FIXTURE, make_app, seed
from backend.tracker import Tracker


def entry(seq, **changes):
    return dict(FIXTURE["drop"], seq=seq, sourceId=f"sync-{seq}") | changes


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.feed = Path(tmp.name) / "feed.json"
        self.store = Collection(self.feed.with_suffix(".sqlite"))
        seed(self.store)
        self.tracker = Tracker(self.store, self.feed)
        self.tokens = {"aaa":"player-a", "bbb":"player-b"}
        self.client = TestClient(make_app(self.store, self.tokens, tracker=self.tracker),
                                 base_url="http://localhost/api/v1/")
        self.auth = {"Authorization":"Bearer aaa"}

    def publish(self, through, *records):
        self.feed.write_text(json.dumps({"character-a":dict(through=through, records=records)}))

    def test_overlap_late_records_and_restart(self):
        self.publish(3, entry(1), entry(3))
        first = self.client.post("tracker/sync", headers=self.auth).json()
        self.assertEqual((first["added"], first["missing"]), (2, 1))
        self.assertEqual(first["firstMissing"], 2)
        pack = self.store.pending("player-a")[0]
        self.assertEqual(pack["earnedAt"], FIXTURE["drop"]["occurredAt"])
        copy = self.store.open_pack("player-a", pack["id"])["copies"][0]
        self.publish(3, entry(2), entry(3))
        restarted = Collection(self.store.path)
        tracker = Tracker(restarted, self.feed)
        result = tracker.sync("player-a")
        self.assertEqual((result["added"], result["missing"]), (1, 0))
        self.assertEqual(len(restarted.pending("player-a")), 2)
        self.assertEqual(restarted.binder("player-a", team=True)["copies"], [copy])
        self.assertEqual(tracker.sync("player-a")["added"], 0)

    def test_malformed_and_conflicting_rows_do_not_award(self):
        self.publish(5, entry(1), entry(1, quantity=2), entry(2, characterId="character-b"),
                     entry(3, sourceId=""), entry(4, itemId="999"), entry(5, designId="forged"))
        status = self.tracker.sync("player-a")
        self.assertEqual(status["added"], 0)
        self.assertTrue(status["issues"])
        self.assertFalse(self.store.pending("player-b"))
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM drops").fetchone()[0], 0)
        self.publish(1, entry(1))
        self.assertEqual(self.tracker.sync("player-a")["added"], 1)
        self.publish(5, entry(1, sourceId="changed"), entry(2, sourceId="sync-1"))
        self.assertTrue(self.tracker.sync("player-a")["issues"])
        self.assertEqual(len(self.store.pending("player-a")), 1)

    def test_access_and_concurrent_retries(self):
        self.publish(1, entry(1))
        self.assertEqual(self.client.post("tracker/sync").status_code, 401)
        self.assertEqual(self.client.post("tracker/sync", headers=self.auth, json=entry(1)).status_code, 422)
        self.assertEqual(self.client.post("tracker/sync", headers={"Authorization":"Bearer bbb"}).status_code, 404)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.tracker.sync, ["player-a"] * 2))
        self.assertEqual(sum(r["added"] for r in results), 1)
        self.assertEqual(len(self.store.pending("player-a")), 1)
        off = TestClient(make_app(self.store, self.tokens), base_url="http://localhost")
        self.assertEqual(off.post("/api/v1/tracker/sync", headers=self.auth).status_code, 404)

    def test_scheduled_retry_and_stale_feed(self):
        self.publish(2, entry(1))
        self.tracker.poll(now=100)
        self.assertEqual(len(self.store.pending("player-a")), 1)
        self.publish(2, entry(1), entry(2))
        self.tracker.poll(now=399)
        self.assertEqual(len(self.store.pending("player-a")), 1)
        self.tracker.poll(now=400)
        self.assertEqual(len(self.store.pending("player-a")), 2)
        self.publish(3, entry(3))
        self.tracker.poll(now=401)
        self.assertEqual(len(self.store.pending("player-a")), 2)
        self.tracker.poll(now=14800)
        self.assertEqual(len(self.store.pending("player-a")), 3)
        self.feed.write_text("{")
        failed = self.tracker.sync("player-a")
        self.assertTrue(failed["issues"])
        self.assertEqual(failed["through"], 3)
        self.publish(1, entry(1))
        self.assertEqual(self.tracker.sync("player-a")["through"], 3)

    def test_replay_does_not_restore_reversed_award(self):
        self.publish(1, entry(1))
        self.tracker.sync("player-a")
        pack, = self.store.pending("player-a")
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO team_moderators VALUES('player-b','test-team')")
        response = self.client.post("moderation/awards/" + pack["id"] + "/reverse",
                                    headers={"Authorization":"Bearer bbb"}, json={"reason":"Wrong team"})
        self.assertEqual(response.status_code, 200)
        report = self.tracker.sync("player-a")
        self.assertEqual((report["added"], report["missing"]), (0, 0))
        self.assertFalse(self.store.pending("player-a"))

    def test_event_uses_occurrence_instead_of_check_time(self):
        start = FIXTURE["drop"]["occurredAt"]
        end = FIXTURE["drop"]["receivedAt"]
        tracker = Tracker(self.store, self.feed, dict(name="Test event", start=start, end=end))
        self.publish(2, entry(1), entry(2, occurredAt=end))
        tracker.sync("player-a")
        for pack in self.store.pending("player-a"):
            self.store.open_pack("player-a", pack["id"])
        copies = self.store.binder("player-a")["copies"]
        self.assertEqual([c["event"] for c in copies], ["Test event", None])
