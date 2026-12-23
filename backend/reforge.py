"""One-step upgrades. The caller holds the league's writer transaction."""
import json
from secrets import choice
from uuid import uuid4

from backend.economy import FACES, STANDARD
from backend import finishes

RECIPES = {"targeted": 3, "random": 5}


def upgrade(designs, recipe, pick=choice):
    if recipe not in RECIPES or len(designs) != RECIPES[recipe]:
        raise ValueError("Select three identical cards or five cards of one material")
    rank, suit, tier = FACES[designs[0]]
    if tier >= 4 or any(FACES[d][2] != tier for d in designs):
        raise ValueError("Use one material from Bronze through Rune")
    if recipe == "targeted":
        if len(set(designs)) != 1:
            raise ValueError("Targeted reforging needs three identical designs")
        return STANDARD[rank, suit, tier + 1]
    return pick([d for d, face in FACES.items() if face[2] == tier + 1])


def reforge(db, event, actor, now, recipe, ids, eligible):
    if len(set(ids)) != len(ids) or not all(uid in eligible for uid in ids):
        raise ValueError("Use distinct, available, natural copies you own in this league")
    design = upgrade([eligible[uid] for uid in ids], recipe)
    pack, uid = uuid4().hex, uuid4().hex
    db.execute("""INSERT INTO packs(id,playerId,awardKey,rule,earnedAt,openedAt,event,fixed_design)
                  VALUES(?,?,?,'reforge-v1',?,?,?,?)""",
               (pack, actor, "forge/" + uid, now, now, event["name"], design))
    db.execute("INSERT INTO league_rewards VALUES(?,?,?)",
               (pack, event["id"], json.dumps([design])))
    db.execute("""INSERT INTO card_copies(copy_id,design_id,owner_id,obtained_at,packId,slot,current_owner_id)
                  VALUES(?,?,?,?,?,0,?)""", (uid, design, actor, now, pack, actor))
    db.execute("INSERT INTO reforges VALUES(?,?)", (uid, recipe))
    db.executemany("INSERT INTO forge_inputs VALUES(?,?)", [(uid, i) for i in ids])
    finishes.ensure_pack_finishes(db, pack, actor, [design])
    return dict(id=uid, design=design, recipe=recipe)
