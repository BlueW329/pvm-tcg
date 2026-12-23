"""Paired league journal. All decisions run under the primary writer lock."""
import json
from uuid import uuid4

from backend import events, finishes
from backend.economy import FACES
from backend.reforge import upgrade


def holdings(db, key):
    # Use the same positions as delivery. This also sees a command's own writes
    # before the team file has been refreshed at commit.
    return {uid: (design, team) for uid, design, team in db.execute("""
        WITH natural AS (
            SELECT a.teamPack||'-'||j.key AS uid,j.value AS design,a.team
            FROM paired_awards a JOIN active_packs p ON p.id=a.personal,json_each(a.designs) j
            WHERE a.event=:key AND a.team IS NOT NULL AND a.dirty=0
        )
        SELECT n.uid,n.design,CASE WHEN pos.uid IS NULL THEN n.team ELSE pos.holder END
        FROM natural n LEFT JOIN team_positions pos ON pos.uid=n.uid
        UNION ALL
        SELECT a.output,a.design,p.holder FROM team_actions a JOIN team_positions p ON p.uid=a.output
        WHERE a.event=:key AND a.undone IS NULL
    """, {"key":key}) if team is not None}


def personal(db, key, actor):
    return {uid:design for uid,design in db.execute("""
        SELECT c.copy_id,c.design_id FROM held_cards c JOIN active_packs p ON p.id=c.packId
        JOIN paired_awards a ON a.personal=c.packId
        WHERE a.event=? AND c.holder=? AND a.contributor=?""", (key,actor,actor))
        if FACES[design][2] < 4}


def forge(db, key, actor, team, now, recipe, ids, eligible):
    if len(set(ids)) != len(ids) or not all(uid in eligible for uid in ids):
        raise ValueError("Select distinct, available natural team cards")
    design = upgrade([eligible[uid] for uid in ids], recipe)
    output = uuid4().hex
    db.execute("""INSERT INTO team_actions(event,actor,created,src,inputs,output,design,recipe)
        VALUES(?,?,?,?,?,?,?,?)""", (key,actor,now,team,json.dumps(ids),output,design,recipe))
    finishes.ensure_team_finish(db, output, actor, design)
    return dict(id=output,design=design,recipe=recipe)


def impact(db, event, *, packs=(), player=None):
    """Follow invalid spend chains forward, once, in acceptance order."""
    key = event["id"]
    packs = set(packs)
    touched = set()
    for pack, team_pack, count in db.execute("""SELECT a.personal,a.teamPack,json_array_length(a.designs)
            FROM paired_awards a JOIN active_packs p ON p.id=a.personal
            WHERE a.event=? AND a.team IS NOT NULL AND (a.contributor=? OR ? IS NULL)""",
            (key,player,player)):
        if player or pack in packs:
            touched.update(f"{team_pack}-{i}" for i in range(count))
    result = dict(trades=[],forges=[],offers=[],hands=[])
    for row in db.execute("SELECT * FROM team_actions WHERE event=? AND undone IS NULL ORDER BY id", (key,)):
        ids = json.loads(row["inputs"])
        if touched.isdisjoint(ids):
            continue
        if row["offer"]:
            result["trades"].append(row["offer"])
            touched.update(ids)
        else:
            result["forges"].append(row["output"])
            touched.add(row["output"])
    # An incoming offer must not revive if the last member leaves and returns.
    empty = None
    if player:
        row = db.execute("""SELECT r.team FROM registrations r
            WHERE r.eventId=:id AND r.playerId=:player AND NOT EXISTS (
                SELECT 1 FROM registrations m WHERE m.eventId=r.eventId AND m.team=r.team
                AND m.playerId<>r.playerId AND NOT EXISTS (
                    SELECT 1 FROM competition_bans b WHERE b.playerId=m.playerId
                    AND b.starts=:start AND b.ends=:end))""",dict(event,player=player)).fetchone()
        empty = row[0] if row else None
    for row in db.execute("SELECT * FROM team_offers WHERE event=? AND status='open' ORDER BY id", (key,)):
        if row["offered"] in touched or row["proposer"] == player or row["dst"] == empty:
            result["offers"].append(row["id"])
    for row in db.execute("SELECT * FROM league_hands WHERE event=? AND points IS NOT 0", (key,)):
        if ((row["points"] is None and row["actor"] == player)
                or not touched.isdisjoint(json.loads(row["hand"])["ids"])):
            result["hands"].append([row["round"],row["team"]])
    return result


def correct(db, event, actor, reason, changes):
    key, stamp = event["id"], events.now()
    for kind, field in (("trades","offer"),("forges","output")):
        db.executemany(f"""UPDATE team_actions SET undone=?,moderator=?,reason=?
            WHERE event=? AND {field}=? AND undone IS NULL""",
            [(stamp,actor,reason,key,x) for x in changes[kind]])
    for kind, status in (("trades","reversed"),("offers","expired")):
        db.executemany("UPDATE team_offers SET status=? WHERE event=? AND id=?",
                       [(status,key,x) for x in changes[kind]])
    # Void independently of the scheduler. Keep settled slots for cooldown and audit.
    db.executemany("UPDATE league_hands SET points=0 WHERE event=? AND round=? AND team=? AND points IS NOT NULL",
                   [(key,n,team) for n,team in changes["hands"]])
    db.executemany("DELETE FROM league_hands WHERE event=? AND round=? AND team=? AND points IS NULL",
                   [(key,n,team) for n,team in changes["hands"]])


def verify_history(db):
    """Independently replay surviving spends when starting or verifying a snapshot."""
    if db.execute("""SELECT 1 FROM team_offers o LEFT JOIN team_actions a ON a.offer=o.id
        WHERE (o.status IN ('accepted','reversed'))<>(a.id IS NOT NULL)
           OR (o.status='reversed')<>(a.undone IS NOT NULL)
           OR (a.id IS NOT NULL AND (a.event<>o.event OR a.src<>o.src OR a.dst<>o.dst
               OR a.actor IS NOT o.responder OR json_extract(a.inputs,'$[0]')<>o.offered))
        LIMIT 1""").fetchone():
        raise ValueError("Team offer disagrees with exchange")
    for key, in db.execute("SELECT DISTINCT event FROM team_actions"):
        cards = {uid:(design,team) for uid,design,team in db.execute("""
            SELECT a.teamPack||'-'||j.key,j.value,a.team
            FROM paired_awards a JOIN active_packs p ON p.id=a.personal,json_each(a.designs) j
            WHERE a.event=? AND a.team IS NOT NULL""", (key,))}
        upgraded = set()
        for src,dst,inputs,output,design,recipe,give,want in db.execute("""
            SELECT a.src,a.dst,a.inputs,a.output,a.design,a.recipe,o.design,o.want
            FROM team_actions a LEFT JOIN team_offers o ON o.id=a.offer
            WHERE a.event=? AND a.undone IS NULL ORDER BY a.id""", (key,)):
            ids = json.loads(inputs)
            if len(set(ids)) != len(ids) or any(uid not in cards for uid in ids):
                raise ValueError("Missing or repeated team input")
            if dst:
                x,y = ids
                if cards[x] != (give,src) or cards[y] != (want,dst):
                    raise ValueError("Invalid team exchange")
                cards[x],cards[y] = (give,dst),(want,src)
            else:
                if not upgraded.isdisjoint(ids) or any(cards[i][1]!=src for i in ids):
                    raise ValueError("Invalid team ingredients")
                expected = upgrade([cards.pop(i)[0] for i in ids],recipe,
                                   pick=lambda choices: design if design in choices else None)
                if design != expected:
                    raise ValueError("Invalid team upgrade")
                cards[output] = (design,src)
                upgraded.add(output)
        if cards != holdings(db,key):
            raise ValueError("Team balances disagree with recorded spends")
