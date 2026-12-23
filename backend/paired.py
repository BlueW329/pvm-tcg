"""Replayable deliveries to a separate SQLite team inventory.

The approval, frozen draw and delivery flag commit in the personal database.
Until delivery succeeds, readers exclude the entire flagged pair from team play.
A journal of team operations makes the separate ownership projection rebuildable.
"""
import json
from datetime import datetime
from pathlib import Path
from secrets import SystemRandom
from uuid import uuid4

from backend import collector, discovery, events, finishes, team_actions
from backend.draws import pack_design
from backend.economy import encounter_reward


def team_path(path):
    return Path(str(path) + ".teams")


def enabled(db, event):
    return bool(event and event.get("id") and db.execute(
        "SELECT 1 FROM paired_events WHERE event=?", (event["id"],)).fetchone())


def attach(db, path, *, create=False):
    target = team_path(path)
    if create and not target.exists():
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
        db.execute("""CREATE TABLE IF NOT EXISTS teamdb.positions(
            event TEXT NOT NULL,uid TEXT PRIMARY KEY,holder TEXT,consumed TEXT)""")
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
    rules = json.loads(config[0])
    # The latest transfer sets the cutoff. Future moves update existing receipts
    # via paired_assignment. A delayed pre-transfer approval stays personal.
    team = db.execute("""SELECT team FROM registrations r WHERE eventId=? AND playerId=?
        AND NOT EXISTS (SELECT 1 FROM event_moves m WHERE m.eventId=r.eventId
            AND m.playerId=r.playerId AND m.fromTeam IS NOT NULL AND m.created>?)""",
        (event_id, pack["playerId"], pack["earnedAt"])).fetchone()
    team = team[0] if team else None
    audit = None
    if rules["version"] == discovery.VERSION and pack["rule"] == "standard-v1":
        designs, audit = discovery.issue(db, SystemRandom(), event_id, pack, team, encounter,
                                         rules, config["start"])
    else:
        designs = draw(db, pack, encounter, rules, config["start"])
    db.execute("""INSERT INTO paired_awards(personal,teamPack,event,contributor,team,designs,approved)
                  VALUES(?,?,?,?,?,?,?)""",
               (pack_id, uuid4().hex, event_id, pack["playerId"], team,
                json.dumps(designs), events.now()))
    finishes.ensure_pack_finishes(db, pack_id, pack["playerId"], designs)
    if audit:
        db.execute("""INSERT INTO discovery_draws(pack,event,player,boss,revision,ordinal,details)
                      VALUES(?,?,?,?,?,?,?)""", audit)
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
    if rebuild or db.execute("SELECT 1 FROM pending_positions LIMIT 1").fetchone():
        scope = "" if rebuild else " WHERE event IN (SELECT event FROM pending_positions)"
        db.execute("DELETE FROM teamdb.positions" + scope)
        db.execute("INSERT INTO teamdb.positions SELECT * FROM team_positions" + scope)
        db.execute("DELETE FROM pending_positions")
    return len(rows)


def check(db):
    """Compare every mirrored receipt and slot against the committed draw."""
    if db.execute("PRAGMA teamdb.integrity_check").fetchone()[0] != "ok" or db.execute(
            "PRAGMA teamdb.foreign_key_check").fetchone():
        raise ValueError("Team database integrity check failed")
    if (db.execute("SELECT 1 FROM pending_positions").fetchone()
            or db.execute("SELECT * FROM team_positions EXCEPT SELECT * FROM teamdb.positions LIMIT 1").fetchone()
            or db.execute("SELECT * FROM teamdb.positions EXCEPT SELECT * FROM team_positions LIMIT 1").fetchone()):
        raise ValueError("Team positions disagree with action history")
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
    team_actions.verify_history(db)


def flush(db, path, *, startup=False, wal=False):
    """Retry pending delivery after a write, and reconcile on startup."""
    if not db.execute("SELECT 1 FROM paired_events LIMIT 1").fetchone():
        return 0
    startup = startup or not team_path(path).is_file()
    if not startup and not db.execute("SELECT 1 FROM paired_awards WHERE dirty=1 UNION ALL SELECT 1 FROM pending_positions LIMIT 1").fetchone():
        return 0
    attach(db, path, create=True)
    if wal:
        db.execute("PRAGMA teamdb.journal_mode=WAL")
    db.execute("BEGIN IMMEDIATE")
    count = deliver(db, rebuild=startup)
    if startup:
        check(db)
    db.execute("COMMIT")
    return count


def inventory(db, path):
    """Expose the team ledger on a reader, retaining inactive copies for audit."""
    attach(db, path)
    # Readers racing a delivery use the committed journal for positions.
    # A missing delivery must never briefly empty every team's binder.
    positions = ("team_positions" if db.execute("SELECT 1 FROM pending_positions LIMIT 1").fetchone()
                 else "teamdb.positions")
    db.execute(f"""CREATE TEMP VIEW team_inventory AS
        SELECT c.id AS copyId,c.design AS designId,c.slot AS position,t.id AS packId,
               t.personal,t.event AS eventId,t.contributor,t.approved AS obtainedAt,
               p.earnedAt,p.event AS recordedEvent,e.name AS eventName,
               coalesce(v.name,t.contributor) AS collector,
               d.title,d.number,d.material,d.slot,d.kind,x.reversedAt,
               CASE WHEN a.dirty=0 AND x.packId IS NULL AND t.reversedAt IS NULL
                         AND t.team=a.team AND t.team=r.team AND b.playerId IS NULL
                    THEN CASE WHEN pos.uid IS NULL THEN t.team ELSE pos.holder END END AS ownerId,
               pos.consumed AS consumedBy,NULL AS reforged,t.team AS originTeam,
               p.openedAt AS personalOpenedAt
        FROM teamdb.receipts t JOIN teamdb.copies c ON c.pack=t.id
        LEFT JOIN {positions} pos ON pos.uid=c.id
        JOIN paired_awards a ON a.personal=t.personal AND a.teamPack=t.id AND a.event=t.event
        JOIN packs p ON p.id=a.personal JOIN events e ON e.id=t.event
        JOIN registrations r ON r.eventId=t.event AND r.playerId=t.contributor
        JOIN card_designs d ON d.design_id=c.design
        LEFT JOIN characters ch ON ch.playerId=t.contributor AND ch.id IN (SELECT characterId FROM verified_names)
        LEFT JOIN verified_names v ON v.characterId=ch.id
        LEFT JOIN award_reversals x ON x.packId=t.personal
        LEFT JOIN competition_bans b ON b.playerId=t.contributor AND b.starts=e.start AND b.ends=e.end
        UNION ALL
        SELECT a.output,a.design,0,'forge/'||a.output,NULL,a.event,a.actor,a.created,a.created,e.name,e.name,
               coalesce(v.name,a.actor),d.title,d.number,d.material,d.slot,d.kind,a.undone,
               CASE WHEN a.undone IS NULL THEN pos.holder END,NULL,a.recipe,a.src,
               a.created AS personalOpenedAt
        FROM team_actions a JOIN events e ON e.id=a.event
        JOIN {positions} pos ON pos.uid=a.output JOIN card_designs d ON d.design_id=a.design
        LEFT JOIN characters ch ON ch.playerId=a.actor AND ch.id IN (SELECT characterId FROM verified_names)
        LEFT JOIN verified_names v ON v.characterId=ch.id
        WHERE a.output IS NOT NULL""")


def personal_reference(db, event, query):
    """Resolve team IDs before applying normal event-scoped review filters."""
    if query:
        row = db.execute("""SELECT personal FROM team_inventory
            WHERE eventId=? AND (copyId=? OR packId=?) LIMIT 1""", (event["id"], query, query)).fetchone()
        if row and row[0]:
            return row[0]
    return query


def binder(db, event, player, *, hide_unopened=False, conceal_jokers=False, exhausted=None):
    rows = db.execute("""
        SELECT c.copyId AS id,c.packId,c.designId,c.ownerId,c.obtainedAt,c.earnedAt,
               c.obtainedAt AS openedAt,c.kind,c.recordedEvent AS event,c.collector,c.reforged,
               c.contributor,c.personalOpenedAt,
               dc.id AS submissionId,dc.reviewerName AS verifiedBy,dc.reviewedAt AS verifiedAt,
               dc.item AS dropItem,
               coalesce(pf.finish_id, tf.finish_id) AS finishId,
               coalesce(pf.coverage, tf.coverage) AS finishCoverage,
               coalesce(pf.pattern, tf.pattern) AS finishPattern,
               coalesce(pf.full_art, tf.full_art) AS finishFullArt,
               coalesce(pf.seed, tf.seed) AS finishSeed,
               coalesce(pf.rule_version, tf.rule_version) AS finishVersion,
               (SELECT coalesce(e.name,dr.encounter) FROM pack_drops pd JOIN drops dr ON dr.id=pd.dropId
                LEFT JOIN encounters e ON e.encounter_id=dr.encounter_id
                WHERE pd.packId=c.personal ORDER BY pd.dropId LIMIT 1) AS source
        FROM team_inventory c JOIN registrations me ON me.eventId=c.eventId AND me.team=c.ownerId
        LEFT JOIN drop_claims dc ON dc.packId=c.personal
        LEFT JOIN pack_finishes pf ON pf.pack=c.personal AND pf.slot=c.position
        LEFT JOIN team_finishes tf ON tf.output=c.copyId AND c.personal IS NULL
        WHERE c.eventId=:id AND me.playerId=:player AND NOT EXISTS (
            SELECT 1 FROM competition_bans WHERE playerId=:player AND starts=:start AND ends=:end)
        ORDER BY c.obtainedAt,c.packId,c.position
    """, dict(event, player=player)).fetchall()
    actual_standard = len({r["designId"] for r in rows if r["kind"] == "standard"})
    actual_joker = 0 if conceal_jokers else len({r["designId"] for r in rows if r["kind"] == "joker"})
    hidden_count = 0
    cards = []
    exhausted = exhausted or {}
    for row in rows:
        item = dict(row)
        contributor = item.pop("contributor")
        personal_opened = item.pop("personalOpenedAt")
        finish = finishes.format_row(
            item.pop("finishId"), item.pop("finishCoverage"), item.pop("finishPattern"),
            item.pop("finishFullArt"), item.pop("finishSeed"), item.pop("finishVersion"),
        )
        if hide_unopened and contributor == player and personal_opened is None:
            hidden_count += 1
            continue
        clean = {k: v for k, v in item.items() if v is not None}
        if finish is not None:
            clean["finish"] = finish
        if clean["id"] in exhausted:
            clean["exhausted"] = exhausted[clean["id"]]
        if conceal_jokers and clean.get("kind") == "joker":
            clean = collector.scrub_copy(clean)
        cards.append(clean)
    return cards, dict(
        hiddenCount=hidden_count,
        actualStandardDesigns=actual_standard,
        actualJokerDesigns=actual_joker,
    )
