"""Frozen reward rules. Add a new version for any odds or input changes."""
import hmac
import json

STANDARD_V1 = "standard-v1"


def draw(seed, rule, source, source_id, slot):
    if rule != STANDARD_V1:
        raise ValueError("Unsupported pack rule")
    # 100 weighted tickets for each of the 52 ranks/suits. Reject the
    # incomplete last block of tickets to keep the mapping uniform.
    count = 5200
    attempt = 0
    while True:
        message = json.dumps([rule, source, source_id, slot, attempt],
                             ensure_ascii=False, separators=(",", ":")).encode()
        value = int.from_bytes(hmac.digest(seed, message, "sha256")[:4], "big")
        if value < (2**32 // count) * count:
            break
        attempt += 1
    weight, position = divmod(value % count, 52)
    deck = sum(weight >= cutoff for cutoff in (50, 77, 92, 98))
    return f"base-{1 + deck * 52 + position:03d}"


def pack_design(db, pack):
    if pack["rule"] in ("mapped-v1", "test-pack-v1"):
        return pack["fixed_design"]
    if pack["rule"] == "fixture-zuk-v1":
        return "base-209"
    rows = db.execute("""
        SELECT s.seed,d.source,d.sourceId FROM pack_drops pd
        JOIN drops d ON d.id=pd.dropId
        JOIN draw_seeds s ON s.playerId=?
        WHERE pd.packId=?
    """, (pack["playerId"], pack["id"])).fetchall()
    if len(rows) != 1:
        raise ValueError("Expected one source and an existing player seed")
    seed, source, source_id = rows[0]
    return draw(seed, pack["rule"], source, source_id, 0)
