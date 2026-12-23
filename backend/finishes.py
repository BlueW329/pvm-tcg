"""Cosmetic-only card finish variations and Bronze full-art chase metadata.

Finishes are frozen once per awarded slot in pack_finishes (mirrored across
paired personal and competitive copies) or per forged team copy in team_finishes.
Cosmetic metadata never alters gameplay rank, suit, material, binder points or poker.
"""
import hmac
import json

from backend.economy import FACES, JOKERS, SET, STANDARD

RULE_VERSION = "finish-v1"

# 17 eligible Bronze chase faces: 4 Aces, 4 Kings, 4 Queens, 4 Jacks, and 7 of Hearts.
BRONZE_FULL_ART = frozenset(
    [STANDARD[rank, suit, 0] for rank in (11, 12, 13, 14) for suit in SET["suits"]]
    + [STANDARD[7, "Hearts", 0]]
)

# Curated finite combinations of coverage x pattern (weights total 10,000).
STANDARD_FINISHES = (
    ("normal", "normal", "none", 4200),
    ("holo-traditional", "holo", "traditional", 1400),
    ("holo-galaxy", "holo", "galaxy", 900),
    ("holo-cracked-ice", "holo", "cracked-ice", 750),
    ("reverse-etched", "reverse", "etched", 850),
    ("reverse-ripple", "reverse", "ripple", 600),
    ("reverse-rune-sigil", "reverse", "rune-sigil", 400),
    ("full-textured", "full", "textured", 400),
    ("full-gilded", "full", "gilded", 300),
    ("full-double-rainbow", "full", "double-rainbow", 200),
)

# Additional full-art chase variants on the 17 eligible Bronze faces (12% chase chance).
BRONZE_CHASE_CHANCE = 1200  # out of 10,000
BRONZE_CHASE_FINISHES = (
    ("full-art-normal", "normal", "none", 4000),
    ("full-art-traditional", "holo", "traditional", 2500),
    ("full-art-galaxy", "holo", "galaxy", 1700),
    ("full-art-gilded", "full", "gilded", 1000),
    ("full-art-double-rainbow", "full", "double-rainbow", 800),
)

# Revealed Prismatic Jokers draw from a curated 5-variant premium foil pool.
JOKER_FINISHES = (
    ("holo-galaxy", "holo", "galaxy", 2600),
    ("holo-cracked-ice", "holo", "cracked-ice", 2200),
    ("reverse-rune-sigil", "reverse", "rune-sigil", 1800),
    ("full-gilded", "full", "gilded", 1800),
    ("full-double-rainbow", "full", "double-rainbow", 1600),
)

JOKER_SET = frozenset(JOKERS)


def allowed_variants(design_id):
    """Finite published variant IDs available for a permanent card design."""
    if design_id in JOKER_SET:
        return [row[0] for row in JOKER_FINISHES]
    base = [row[0] for row in STANDARD_FINISHES]
    if design_id in BRONZE_FULL_ART:
        return base + [row[0] for row in BRONZE_CHASE_FINISHES]
    return base


def variant_total(design_id):
    return len(allowed_variants(design_id))


def _pick_weighted(table, ticket):
    cursor = 0
    for finish_id, coverage, pattern, weight in table:
        cursor += weight
        if ticket < cursor:
            return finish_id, coverage, pattern
    finish_id, coverage, pattern, _ = table[-1]
    return finish_id, coverage, pattern


def roll_finish(seed_bytes, key, slot, design_id):
    """Deterministically derive a copy finish from the player's 32-byte draw seed."""
    payload = json.dumps([RULE_VERSION, key, slot, design_id],
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    digest = hmac.digest(seed_bytes, payload, "sha256")
    primary = int.from_bytes(digest[:4], "big") % 10000
    chase_roll = int.from_bytes(digest[4:8], "big") % 10000
    placement_seed = int.from_bytes(digest[8:12], "big") & 0x7FFFFFFF
    if design_id in JOKER_SET:
        finish_id, coverage, pattern = _pick_weighted(JOKER_FINISHES, primary)
        full_art = 0
    elif design_id in BRONZE_FULL_ART and chase_roll < BRONZE_CHASE_CHANCE:
        finish_id, coverage, pattern = _pick_weighted(BRONZE_CHASE_FINISHES, primary)
        full_art = 1
    else:
        finish_id, coverage, pattern = _pick_weighted(STANDARD_FINISHES, primary)
        full_art = 0
    return dict(
        id=finish_id,
        coverage=coverage,
        pattern=pattern,
        fullArt=bool(full_art),
        seed=placement_seed,
        version=RULE_VERSION,
    )


def _player_seed(db, player_id):
    row = db.execute("SELECT seed FROM draw_seeds WHERE playerId=?", (player_id,)).fetchone()
    if not row:
        return player_id.encode("utf-8")
    seed = row[0]
    return seed if isinstance(seed, (bytes, bytearray)) else str(seed).encode("utf-8")


def ensure_pack_finishes(db, pack_id, player_id, designs):
    """Persist frozen finishes for each slot of a pack once; idempotent on replay."""
    seed_bytes = _player_seed(db, player_id)
    rows = []
    for slot, design_id in enumerate(designs):
        meta = roll_finish(seed_bytes, pack_id, slot, design_id)
        rows.append((
            pack_id, slot, meta["id"], meta["coverage"], meta["pattern"],
            int(meta["fullArt"]), meta["seed"], meta["version"],
        ))
    db.executemany("""
        INSERT INTO pack_finishes(pack,slot,finish_id,coverage,pattern,full_art,seed,rule_version)
        VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(pack,slot) DO NOTHING
    """, rows)


def ensure_team_finish(db, output_id, actor_id, design_id):
    """Persist frozen finish for a team-reforged output copy."""
    seed_bytes = _player_seed(db, actor_id)
    meta = roll_finish(seed_bytes, "team-forge/" + output_id, 0, design_id)
    db.execute("""
        INSERT INTO team_finishes(output,finish_id,coverage,pattern,full_art,seed,rule_version)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(output) DO NOTHING
    """, (output_id, meta["id"], meta["coverage"], meta["pattern"],
          int(meta["fullArt"]), meta["seed"], meta["version"]))
    return meta


def format_row(finish_id, coverage, pattern, full_art, seed, version):
    if finish_id is None:
        return None
    return dict(
        id=finish_id,
        coverage=coverage,
        pattern=pattern,
        fullArt=bool(full_art),
        seed=seed,
        version=version,
    )


def catalogue_metadata():
    """Published finite variant rules exposed in /data/base-set.json."""
    return dict(
        version=RULE_VERSION,
        bronzeFullArt=sorted(BRONZE_FULL_ART),
        standard=[dict(id=f, coverage=c, pattern=p) for f, c, p, _ in STANDARD_FINISHES],
        bronzeChase=[dict(id=f, coverage=c, pattern=p, fullArt=True) for f, c, p, _ in BRONZE_CHASE_FINISHES],
        joker=[dict(id=f, coverage=c, pattern=p) for f, c, p, _ in JOKER_FINISHES],
    )


def summarize_variations(db, cards, *, player=None, team=False):
    """Count distinct legitimately obtained variants per design (excluding reversed/sealed)."""
    by_design = {}
    for card in cards:
        if card.get("sealed"):
            continue
        finish = card.get("finish")
        if finish and finish.get("id"):
            by_design.setdefault(card["designId"], set()).add(finish["id"])
    if not team and player:
        # Retain historical personal discovery across reforges/trades while excluding
        # invalidated awards via active_packs and concealing unreleased Jokers.
        rows = db.execute("""
            SELECT c.design_id, f.finish_id, p.id AS packId
            FROM copy_history c
            JOIN active_packs p ON p.id=c.packId
            JOIN pack_finishes f ON f.pack=c.packId AND f.slot=c.slot
            WHERE c.owner_id=?
             AND NOT EXISTS (
                 SELECT 1 FROM paired_awards a
                 JOIN collector_events ce ON ce.event=a.event
                 WHERE a.personal=p.id AND c.design_id IN (
                     SELECT design_id FROM card_designs WHERE kind='joker'
                 ) AND NOT EXISTS (SELECT 1 FROM joker_releases jr WHERE jr.event=a.event)
             )
        """, (player,))
        for design_id, finish_id, _ in rows:
            by_design.setdefault(design_id, set()).add(finish_id)
    return {
        design_id: dict(
            obtained=len(seen),
            total=variant_total(design_id),
            variants=sorted(seen),
        )
        for design_id, seen in sorted(by_design.items())
        if design_id in FACES
    }
