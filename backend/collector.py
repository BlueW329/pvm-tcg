"""Collector-experience event flags, sealed Prismatic Joker concealment and release ledger."""
from backend.economy import JOKERS

SEALED_DESIGN_ID = "joker-sealed"
SEALED_TITLE = "Sealed Prismatic"
SEALED_VEIL_TEXT = "Something stirs beyond the veil. It does not yet deem you worthy of an audience."
JOKER_SET = frozenset(JOKERS)


def enabled(db, event_id):
    if not event_id:
        return False
    return bool(db.execute("SELECT 1 FROM collector_events WHERE event=?", (event_id,)).fetchone())


def jokers_released(db, event_id):
    if not enabled(db, event_id):
        return True
    return bool(db.execute("SELECT 1 FROM joker_releases WHERE event=?", (event_id,)).fetchone())


def release_info(db, event_id):
    if not event_id:
        return None
    row = db.execute("""
        SELECT r.event, r.actor, r.releasedAt, r.reason, coalesce(v.name, r.actor) AS actorName
        FROM joker_releases r
        LEFT JOIN characters c ON c.playerId=r.actor AND c.id IN (SELECT characterId FROM verified_names)
        LEFT JOIN verified_names v ON v.characterId=c.id
        WHERE r.event=?
    """, (event_id,)).fetchone()
    return dict(row) if row else None


def any_jokers_sealed(db):
    """True when at least one collector event still has sealed Jokers."""
    return bool(db.execute("""
        SELECT 1 FROM collector_events ce
        WHERE NOT EXISTS (SELECT 1 FROM joker_releases jr WHERE jr.event=ce.event)
        LIMIT 1
    """).fetchone())


def hidden_art(db):
    if not any_jokers_sealed(db):
        return set()
    return {row[0] for row in db.execute("""
        SELECT * FROM current_joker_art EXCEPT SELECT * FROM released_joker_art
    """)}


def sealed_personal_packs(db):
    """Personal pack IDs belonging to collector events whose Jokers are not yet released."""
    return {
        row[0] for row in db.execute("""
            SELECT a.personal FROM paired_awards a
            JOIN collector_events ce ON ce.event=a.event
            WHERE NOT EXISTS (SELECT 1 FROM joker_releases jr WHERE jr.event=a.event)
        """)
    }


def is_joker(design_id, kind=None):
    return kind == "joker" or design_id in JOKER_SET or design_id == SEALED_DESIGN_ID


def scrub_copy(copy_dict):
    """Remove all design-identifying fields from a sealed Joker copy before leaving the server."""
    clean = dict(copy_dict)
    clean["designId"] = SEALED_DESIGN_ID
    clean["kind"] = "joker"
    clean["material"] = "Prismatic"
    clean["sealed"] = True
    clean.pop("finish", None)
    if "title" in clean:
        clean["title"] = SEALED_TITLE
    if "number" in clean:
        clean["number"] = 0
    if "slot" in clean:
        clean["slot"] = 0
    return clean


def release_jokers(db, event_id, actor, reason, stamp):
    """Idempotent, audited organiser command to unveil and unlock an event's Jokers."""
    if not enabled(db, event_id):
        raise ValueError("Choose a collector-experience paired event")
    inserted = bool(db.execute("""
        INSERT INTO joker_releases(event, actor, releasedAt, reason)
        VALUES(?, ?, ?, ?) ON CONFLICT(event) DO NOTHING
    """, (event_id, actor, stamp, reason)).rowcount)
    if inserted:
        db.execute("INSERT OR REPLACE INTO released_joker_art SELECT * FROM current_joker_art")
    info = release_info(db, event_id)
    return dict(
        event=event_id,
        jokersReleased=True,
        alreadyReleased=not inserted,
        releasedAt=info["releasedAt"],
        actor=info["actorName"],
        reason=info["reason"],
    )
