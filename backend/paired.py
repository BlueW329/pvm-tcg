"""Replayable deliveries to a separate SQLite team inventory.

The approval, frozen draw and delivery flag commit in the personal database.
Until delivery succeeds, readers exclude the entire flagged pair from team play.
The team database has no independent spend operations until stage 5.
"""
import json
from datetime import datetime
from secrets import SystemRandom

from backend.economy import encounter_reward
from pathlib import Path
from uuid import uuid4

from backend import events
from backend.draws import pack_design


def team_path(path):
    return Path(str(path) + ".teams")


def enabled(db, event):
    return bool(event and event.get("id") and db.execute(
        "SELECT 1 FROM paired_events WHERE event=?", (event["id"],)).fetchone())


def attach(db, path, *, create=False):
    target = team_path(path)
    if create:
        target.touch(mode=0o600, exist_ok=True)
    if not target.is_file():
        raise ValueError("Missing team inventory. Run paired recovery.")
    db.execute("ATTACH DATABASE ? AS teamdb", (str(target),))
    if create:
        db.execute("""CREATE TABLE IF NOT EXISTS teamdb.receipts(
            id TEXT PRIMARY KEY, personal TEXT UNIQUE NOT NULL, event TEXT NOT NULL,
            contributor TEXT NOT NULL, team TEXT, approved TEXT NOT NULL, reversedAt TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS teamdb.copies(
            id TEXT PRIMARY KEY, pack TEXT NOT NULL REFERENCES receipts,
            slot INTEGER NOT NULL, design TEXT NOT NULL, UNIQUE(pack,slot))""")
        db.execute("CREATE INDEX IF NOT EXISTS teamdb.by_team ON receipts(event,team)")


def draw(db, pack, encounter, rules, start):
    if rules["version"] == "dual-v1" or pack["rule"] != "standard-v1":
        return [pack_design(db, pack)]
    day = (datetime.fromisoformat(pack["earnedAt"]) - datetime.fromisoformat(start)).days
    return encounter_reward(SystemRandom(), rules, encounter, day)


def freeze(db, event_id, pack_id, encounter):
    config = db.execute("SELECT rules,start FROM paired_events JOIN events ON id=event WHERE event=?", (event_id,)).fetchone()
    if not config:
        return False
    pack = db.execute("SELECT * FROM packs WHERE id=?", (pack_id,)).fetchone()
    designs = draw(db, pack, encounter, json.loads(config[0]), config["start"])
    # The latest transfer sets the cutoff. Future moves update existing receipts
    # via paired_assignment. A delayed pre-transfer approval stays personal.
    team = db.execute("""SELECT team FROM registrations r WHERE eventId=? AND playerId=?
        AND NOT EXISTS (SELECT 1 FROM event_moves m WHERE m.eventId=r.eventId
            AND m.playerId=r.playerId AND m.fromTeam IS NOT NULL AND m.created>?)""",
        (event_id, pack["playerId"], pack["earnedAt"])).fetchone()
    db.execute("""INSERT INTO paired_awards(personal,teamPack,event,contributor,team,designs,approved)
                  VALUES(?,?,?,?,?,?,?)""",
               (pack_id, uuid4().hex, event_id, pack["playerId"], team[0] if team else None,
                json.dumps(designs), events.now()))
    return True


def deliver(db, *, rebuild=False):
    """Called under a writer lock. Replaying a receipt preserves every slot ID."""
    where = "" if rebuild else "WHERE a.dirty=1"
    rows = db.execute(f"""SELECT a.*,r.reversedAt FROM paired_awards a
        LEFT JOIN award_reversals r ON r.packId=a.personal {where}""").fetchall()
    for row in rows:
        db.execute("""INSERT INTO teamdb.receipts VALUES
            (:teamPack,:personal,:event,:contributor,:team,:approved,:reversedAt)
            ON CONFLICT(id) DO UPDATE SET team=excluded.team,reversedAt=excluded.reversedAt""",
            dict(row))
        db.executemany("""INSERT INTO teamdb.copies VALUES(?,?,?,?)
            ON CONFLICT(pack,slot) DO NOTHING""",
            [(f"{row['teamPack']}-{slot}", row["teamPack"], slot, design)
             for slot,design in enumerate(json.loads(row["designs"]))])
        db.execute("UPDATE paired_awards SET dirty=0 WHERE personal=?", (row["personal"],))
    return len(rows)


def check(db):
    """Compare every mirrored receipt and slot against the committed draw."""
    if db.execute("PRAGMA teamdb.integrity_check").fetchone()[0] != "ok" or db.execute(
            "PRAGMA teamdb.foreign_key_check").fetchone():
        raise ValueError("Team database integrity check failed")
    if db.execute("""SELECT 1 FROM paired_awards a
        JOIN packs p ON p.id=a.personal
        LEFT JOIN award_reversals v ON v.packId=a.personal
        LEFT JOIN teamdb.receipts t ON t.id=a.teamPack
        WHERE a.dirty OR t.personal IS NOT a.personal OR t.event IS NOT a.event
          OR t.contributor IS NOT a.contributor OR a.contributor IS NOT p.playerId
          OR t.team IS NOT a.team OR t.approved IS NOT a.approved OR t.reversedAt IS NOT v.reversedAt
          OR json_array_length(a.designs)<>(SELECT count(*) FROM teamdb.copies c WHERE c.pack=t.id)
          OR EXISTS(SELECT 1 FROM json_each(a.designs) d LEFT JOIN teamdb.copies c
             ON c.pack=t.id AND c.slot=d.key LEFT JOIN card_designs cd ON cd.design_id=d.value
             WHERE c.design IS NOT d.value OR c.id IS NOT t.id||'-'||d.key OR cd.design_id IS NULL)
        UNION ALL SELECT 1 FROM teamdb.receipts t LEFT JOIN paired_awards a ON a.teamPack=t.id
        WHERE a.personal IS NULL LIMIT 1""").fetchone():
        raise ValueError("Team inventory disagrees with paired awards")


def flush(db, path, *, startup=False):
    """Retry pending delivery after a write, and reconcile on startup."""
    if not db.execute("SELECT 1 FROM paired_events LIMIT 1").fetchone():
        return 0
    startup = startup or not team_path(path).is_file()
    if not startup and not db.execute("SELECT 1 FROM paired_awards WHERE dirty=1 LIMIT 1").fetchone():
        return 0
    attach(db, path, create=True)
    db.execute("BEGIN IMMEDIATE")
    count = deliver(db, rebuild=startup)
    if startup:
        check(db)
    db.execute("COMMIT")
    return count
