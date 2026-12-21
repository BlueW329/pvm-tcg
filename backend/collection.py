"""Persistent collection operations. Each request owns its SQLite connection."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend.draws import pack_design


class Collection:
    def __init__(self, path):
        self.path = path
        with self.connect(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            migrations = ("001_collection.sql", "002_pack_earned_at.sql", "003_accounts.sql",
                          "004_draw_seeds.sql")
            if not 0 <= version <= len(migrations):
                raise RuntimeError(f"Unknown database version {version}")
            for index in range(version, len(migrations)):
                migration = Path(__file__).parent / "migrations" / migrations[index]
                # autocommit=True keeps the explicit BEGIN across executescript.
                db.executescript(migration.read_text(encoding="utf-8"))
                db.execute(f"PRAGMA user_version={index + 1}")

    @contextmanager
    def connect(self, *, write=False):
        db = sqlite3.connect(self.path, autocommit=True, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            # Obtain the writer lock before checking an award or opened state.
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.execute("COMMIT")
        finally:
            db.close()  # Rolls back an unfinished transaction on errors.

    def accept(self, drop, *, evidence, rule):
        """Trusted adapter input only. This rule awards one pack per drop."""
        with self.connect(write=True) as db:
            db.execute("""
                INSERT INTO drops(source,sourceId,characterId,itemId,quantity,encounter,
                                  occurredAt,receivedAt,evidence)
                VALUES(:source,:sourceId,:characterId,:itemId,:quantity,:encounter,
                       :occurredAt,:receivedAt,:evidence)
                ON CONFLICT(source,sourceId) DO NOTHING
            """, {**drop, "evidence": evidence})
            row = db.execute("""
                SELECT d.*, c.playerId FROM drops d JOIN characters c ON c.id=d.characterId
                WHERE source=:source AND sourceId=:sourceId
            """, drop).fetchone()
            if any(row[k] != v for k, v in drop.items() if k != "receivedAt"):
                raise ValueError("Source identity reused for a different drop")
            key = f"single-drop/{row['id']}"
            prior = db.execute("SELECT id FROM packs WHERE awardKey=?", (key,)).fetchone()
            if prior:
                return self._pack(db, prior["id"])
            pack_id = uuid4().hex
            # A delayed sync must not shift a reward into a different spotlight.
            db.execute("""
                INSERT INTO packs(id,playerId,awardKey,rule,earnedAt) VALUES(?,?,?,?,?)
            """, (pack_id, row["playerId"], key, rule, row["occurredAt"]))
            db.execute("INSERT INTO pack_drops VALUES(?,?)", (pack_id, row["id"]))
            return self._pack(db, pack_id)

    @staticmethod
    def _pack(db, pack_id):
        row = db.execute("SELECT id,playerId,earnedAt,openedAt FROM packs WHERE id=?", (pack_id,)).fetchone()
        sources = db.execute("""
            SELECT sourceId FROM drops JOIN pack_drops ON drops.id=dropId
            WHERE packId=? ORDER BY dropId
        """, (pack_id,))
        return {**row, "sourceIds": [s[0] for s in sources],
                "state": "opened" if row["openedAt"] else "pending"}

    def pending(self, player):
        with self.connect() as db:
            rows = db.execute("""
                SELECT id FROM packs WHERE playerId=? AND openedAt IS NULL ORDER BY earnedAt, rowid
            """, (player,))
            return [self._pack(db, row[0]) for row in rows]

    def open_pack(self, player, pack_id):
        with self.connect(write=True) as db:
            pack = db.execute("SELECT * FROM packs WHERE id=? AND playerId=?",
                              (pack_id, player)).fetchone()
            if not pack:
                raise LookupError("Pack not found")
            if pack["openedAt"] is None:
                design_id = pack_design(db, pack)
                now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                db.execute("UPDATE packs SET openedAt=? WHERE id=?", (now, pack_id))
                db.execute("INSERT INTO copies(id,packId,slot,designId) VALUES(?,?,0,?)",
                           (uuid4().hex, pack_id, design_id))
            return {"pack": self._pack(db, pack_id),
                    "copies": self._copies(db, "p.id=?", pack_id)}

    @staticmethod
    def _copies(db, condition, key):
        # The owner is the recipient of the pack for this non-trading MVP.
        rows = db.execute(f"""
            SELECT c.id,c.packId,c.designId,p.playerId AS ownerId,p.earnedAt,p.openedAt,d.kind
            FROM copies c JOIN packs p ON p.id=c.packId
            JOIN players m ON m.id=p.playerId JOIN designs d ON d.id=c.designId
            WHERE {condition} ORDER BY c.rowid
        """, (key,))
        return [dict(row) for row in rows]

    def binder(self, player, *, team=False):
        with self.connect() as db:
            condition = "m.teamId=(SELECT teamId FROM players WHERE id=?)" if team else "p.playerId=?"
            cards = self._copies(db, condition, player)
            def distinct(kind):
                return len({c["designId"] for c in cards if c["kind"] == kind})
            return {"copies": cards, "standardDesigns": distinct("standard"),
                    "jokerDesigns": distinct("joker")}
