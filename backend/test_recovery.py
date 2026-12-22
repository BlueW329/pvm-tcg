import json
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.accounts import approve, verified_character
from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role
from backend.pack_tester import issue
from backend.recovery import snapshot, verify
from backend.standings import standings
from backend.tracker import Tracker


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.live, self.backup, self.target = [root / name for name in
                                              ("live.sqlite", "backup.sqlite", "restored.sqlite")]
        self.store = Collection(self.live)
        seed(self.store)

    def test_two_team_rehearsal(self):
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO teams VALUES('other')")
        client = TestClient(make_app(self.store, {}), base_url="http://localhost/api/v1/")
        users = []
        feed = self.live.with_suffix(".json")
        data = {}
        for i, team in enumerate(("test-team", "test-team", "other", "other")):
            name = f"Tester{i}"
            credentials = dict(username=name, password=secrets.token_hex(16))
            token = client.post("register", json=credentials).json()["token"]
            headers = {"Authorization":"Bearer " + token}
            code = client.post("character", headers=headers, json={"name":name}).json()["code"]
            approve(self.store, name, name, code, team)
            player = client.get("me", headers=headers).json()["playerId"]
            users.append((player, headers, credentials))
            character = verified_character(self.store, name)
            row = dict(FIXTURE["drop"], seq=1, characterId=character, sourceId=f"pilot-{i}")
            data[character] = dict(through=1, records=[row])
            for pack in issue(self.store, player, uuid4(), None):
                self.store.open_pack(player, pack)
        feed.write_text(json.dumps(data))
        Tracker(self.store, feed).poll()
        set_role(self.store, "Tester0", "moderator")
        owner, headers, credentials = users[0]
        reversed_pack = self.store.binder(users[1][0])["copies"][0]["packId"]
        path = "moderation/awards/" + reversed_pack + "/reverse"
        self.assertEqual(client.post(path, headers=headers, json={"reason":"Pilot correction"}).status_code, 200)

        report = snapshot(self.live, self.backup)
        self.assertEqual((report["copies"], report["pending"], report["reversed"]), (39, 4, 1))
        self.assertEqual(verify(self.backup), report)
        self.assertEqual(snapshot(self.backup, self.target), report)
        self.assertEqual(client.get("me", headers=headers).status_code, 200)
        restored = Collection(self.target)
        app = TestClient(make_app(restored, {}), base_url="http://localhost/api/v1/")
        self.assertEqual(app.get("me", headers=headers).status_code, 401)
        token = app.post("login", json=credentials).json()["token"]
        audit = app.get("moderation/awards?q=" + reversed_pack,
                        headers={"Authorization":"Bearer " + token}).json()
        self.assertEqual(audit[0]["reason"], "Pilot correction")
        for i, (player, _, _) in enumerate(users):
            for team in (False, True):
                self.assertEqual(restored.binder(player, team=team), self.store.binder(player, team=team))
            self.assertEqual(len(restored.binder(player, team=True)["copies"]), 19 if i<2 else 20)
            self.assertEqual(standings(restored, player, None), standings(self.store, player, None))
            self.assertEqual(Tracker(restored, feed).sync(player)["added"], 0)
            self.assertEqual(restored.pending(player), self.store.pending(player))
        # Newly opened copies get fresh IDs and timestamps. Compare only the seeded
        # design after every pre-restore inventory has been checked.
        for player, _, _ in users:
            pending, = restored.pending(player)
            def reveal(store):
                return store.open_pack(player, pending["id"])["copies"][0]["designId"]
            self.assertEqual(reveal(restored), reveal(self.store))

    def test_wal_snapshot_excludes_uncommitted_writes(self):
        with closing(sqlite3.connect(self.live)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            record_drop(self.store, FIXTURE["drop"])
            db.execute("INSERT INTO teams VALUES('uncommitted')")
            self.assertEqual(snapshot(self.live, self.backup)["pending"], 1)
            db.rollback()
        with Collection(self.backup).connect() as db:
            self.assertFalse(db.execute("SELECT id FROM teams WHERE id='uncommitted'").fetchone())

    def test_no_overwrite_or_accidental_creation(self):
        with self.assertRaises(FileNotFoundError):
            snapshot(self.backup, self.target)
        self.assertFalse(self.backup.exists())
        self.target.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            snapshot(self.live, self.target)
        self.assertEqual(self.target.read_bytes(), b"keep")
        Path(str(self.backup)+"-wal").touch()
        with self.assertRaises(FileExistsError):
            snapshot(self.live, self.backup)

    def test_missing_table_and_invalid_input(self):
        self.backup.write_bytes(b"not a database")
        with self.assertRaises((ValueError, sqlite3.Error)):
            snapshot(self.backup, self.target)
        with self.store.connect(write=True) as db:
            db.execute("DROP TABLE fixture_sync")
        with self.assertRaises(ValueError):
            snapshot(self.live, self.target)
        self.assertFalse(self.target.exists())

    def test_incomplete_database_is_rejected(self):
        pack = record_drop(self.store, FIXTURE["drop"])
        self.store.open_pack("player-a", pack["id"])
        with self.store.connect(write=True) as db:
            db.execute("DELETE FROM card_copies")
        with self.assertRaises(ValueError):
            snapshot(self.live, self.backup)
        self.assertFalse(self.backup.exists())
        with self.assertRaises(ValueError):
            verify(self.live)
