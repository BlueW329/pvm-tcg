"""Operator-granted competition administration and internal one-for-one swap ledger."""
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field


def utc():
    return datetime.now(timezone.utc).isoformat().replace("+00:00","Z")


def banned(db, player, event):
    return bool(event and db.execute("""
        SELECT 1 FROM competition_bans WHERE playerId=? AND starts=? AND ends=?
    """, (player,event["start"],event["end"])).fetchone())


def trade(store, event, a, x, b, y):
    """Internal settlement only. No public exchange, offers or token spending yet."""
    with store.connect(write=True) as db:
        if not event or a==b or x==y or any(banned(db,p,event) for p in (a,b)):
            raise ValueError("Ineligible swap")
        teams = set()
        for player, card in ((a,x),(b,y)):
            owner = db.execute("""
                SELECT m.teamId FROM held_cards c JOIN active_packs p ON p.id=c.packId
                JOIN players m ON m.id=c.holder
                WHERE c.copy_id=? AND c.holder=? AND p.earnedAt>=? AND p.earnedAt<?
            """, (card,player,event["start"],event["end"])).fetchone()
            if not owner:
                raise ValueError("Invalid holder or award")
            teams.add(owner[0])
        if len(teams)!=1:
            raise ValueError("Different teams")
        return db.execute("""
            INSERT INTO trade_swaps(starts,ends,a,b,x,y,created) VALUES(?,?,?,?,?,?,?)
        """, (event["start"],event["end"],a,b,x,y,utc())).lastrowid


def plan(db, copies, player=None):
    # Only the revoked physical copies carry invalid provenance. Never follow
    # their counterpart cards or expand the scope based on a trader's identity.
    revoked = frozenset(copies)
    if not revoked:
        return []
    changes = []
    for row in db.execute("SELECT * FROM live_swaps ORDER BY id"):
        if row["x"] not in revoked and row["y"] not in revoked:
            continue
        pair = (row["a"],row["b"])
        window = {"start":row["starts"],"end":row["ends"]}
        recipients = [p for p in pair if p!=player and not banned(db,p,window)]
        changes.append((row["id"],recipients))
    return changes


def unwind(db, changes, *, ban=None, pack=None):
    for trade_id, players in reversed(changes):
        db.execute("INSERT INTO trade_undo VALUES(?,?,?,?)", (trade_id,ban,pack,utc()))
        db.executemany("INSERT INTO trade_credits VALUES(?,?)", [(trade_id,p) for p in players])


def authorize(db, actor, event):
    if not event:
        raise HTTPException(409,"No competition configured")
    if banned(db,actor,event) or not db.execute(
            "SELECT 1 FROM competition_admins WHERE playerId=?", (actor,)).fetchone():
        raise HTTPException(403,"Competition admin required")


class Ban(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    reason: str = Field(min_length=1,max_length=500)
    preview: dict | None = None


def review(store, actor, player, event, reason=None, preview=None):
    with store.connect(write=reason is not None) as db:
        authorize(db,actor,event)
        if actor==player:
            raise HTTPException(409,"You cannot ban yourself")
        target = db.execute("""SELECT m.teamId,v.name FROM players m JOIN characters c ON c.playerId=m.id
                               JOIN verified_names v ON v.characterId=c.id WHERE m.id=?""",(player,)).fetchone()
        if not target:
            raise HTTPException(404,"Verified participant not found")
        if banned(db,player,event):
            raise HTTPException(409,"Already banned for this competition")
        start,end = event["start"],event["end"]
        rows = db.execute("""
            SELECT p.id,c.copy_id FROM active_packs p LEFT JOIN card_copies c ON c.packId=p.id
            WHERE p.playerId=? AND p.earnedAt>=? AND p.earnedAt<?
        """, (player,start,end)).fetchall()
        packs = {r[0] for r in rows}
        copies = {r[1] for r in rows if r[1]}
        changes = plan(db,copies,player)
        result = dict(name=target["name"],event=event,packs=len(packs),copies=len(copies),
                      trades=len(changes),bonuses=sum(len(r) for _,r in changes))
        if reason is None:
            return result
        if preview is not None and preview != result:
            raise HTTPException(409,"The impact changed. Select the participant again to review.")
        now = utc()
        ban = db.execute("""
            INSERT INTO competition_bans(starts,ends,event,playerId,actor,reason,created)
            VALUES(?,?,?,?,?,?,?)
        """, (start,end,event["name"],player,actor,reason,now)).lastrowid
        unwind(db,changes,ban=ban)
        db.executemany("INSERT INTO award_reversals VALUES(?,?,?,?,?)",
                       [(pid,actor,target["teamId"],now,reason) for pid in packs])
        return dict(result,banId=ban)


def install_competition(app,store,identify,event):
    @app.get("/api/v1/competition/roster")
    def roster(actor: str=Depends(identify)):
        with store.connect() as db:
            authorize(db,actor,event)
            rows = db.execute("""
                SELECT m.id,m.teamId,v.name,b.reason,b.created,b.actor,coalesce(av.name,b.actor) AS actorName FROM players m
                JOIN characters c ON c.playerId=m.id JOIN verified_names v ON v.characterId=c.id
                LEFT JOIN competition_bans b ON b.playerId=m.id AND b.starts=? AND b.ends=?
                LEFT JOIN characters ac ON ac.playerId=b.actor AND ac.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names av ON av.characterId=ac.id
                WHERE m.id<>? ORDER BY v.name
            """,(event["start"],event["end"],actor))
            return dict(event=event,players=list(map(dict,rows)))

    @app.get("/api/v1/competition/bans/{player}")
    def preview(player: str, actor: str=Depends(identify)):
        return review(store,actor,player,event)

    @app.post("/api/v1/competition/bans/{player}")
    def disqualify(player: str, body: Ban, actor: str=Depends(identify)):
        return review(store,actor,player,event,body.reason,body.preview)
