"""Opt-in pack dispenser for testing real collections on the local server."""
import hmac
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.competition import banned
from backend.events import selected_event, now as clock

SOURCE = ("You naughty little loot goblin. Confess to an admin before I check the logs. "
          "Oh look. You’re in the logs.")
TIERS = ("Bronze", "Steel", "Mithril", "Rune", "Dragon", "Prismatic",
         "Bronze", "Steel", "Mithril", "Rune")


def issue(store, player, batch, event, *, pilot=False):
    with store.connect(write=True) as db:
        now=clock()
        active=db.execute("SELECT id,name,start,end FROM events WHERE start<=? AND end>?",
                          (now,now)).fetchone()
        if pilot:
            if not active or not event or event.get("id")!=active["id"]:
                raise HTTPException(409,"Choose a competition currently in progress")
        if active:
            if db.execute("SELECT 1 FROM paired_events WHERE event=?", (active["id"],)).fetchone():
                raise HTTPException(409,"Practice packs are disabled for two-pack events")
            event=dict(active)
            if not db.execute("SELECT 1 FROM registrations WHERE eventId=? AND playerId=?",
                              (event["id"],player)).fetchone():
                raise HTTPException(403,"Registration required")
            if pilot:
                batch=UUID(hex=event["id"])
        if banned(db,player,event):
            raise HTTPException(403,"Disqualified from this competition")
        character = db.execute("""
            SELECT c.id,s.seed FROM characters c JOIN draw_seeds s ON s.playerId=c.playerId
            WHERE c.playerId=? AND (c.id IN ('character-a','character-b')
                OR EXISTS (SELECT 1 FROM verified_names v WHERE v.characterId=c.id))
        """, (player,)).fetchone()
        if not character:
            raise HTTPException(403, "Link your character first")
        prefix = f"test-pack-v1/{player}/{batch.hex}/"
        previous = db.execute("""
            SELECT id FROM packs WHERE playerId=? AND awardKey GLOB ? ORDER BY awardKey
        """, (player, prefix + '*')).fetchall()
        if previous:
            return [row[0] for row in previous]

        # Rank permanent design IDs with this player's seed. Pick without replacement.
        pools = {}
        for tier, design in db.execute("SELECT material,design_id FROM card_designs"):
            key = hmac.digest(character["seed"], (prefix + design).encode(), "sha256")
            pools.setdefault(tier, []).append((key,design))
        for pool in pools.values():
            pool.sort()
        label = event["name"] if event and event["start"] <= now < event["end"] else None
        ids = []
        for slot, tier in enumerate(TIERS):
            if not pools.get(tier):
                raise HTTPException(409, f"Insufficient {tier} designs for this batch")
            design = pools[tier].pop()[1]
            key = prefix + str(slot)
            drop_id = db.execute("""
                INSERT INTO drops(source,sourceId,characterId,itemId,quantity,encounter,
                                  occurredAt,receivedAt,evidence)
                VALUES(?,?,?,?,1,'Test pack dispenser',?,?,'test-pack')
            """, (SOURCE,key,character["id"],tier,now,now)).lastrowid
            pack_id = uuid4().hex
            db.execute("""
                INSERT INTO packs(id,playerId,awardKey,rule,earnedAt,event,fixed_design)
                VALUES(?,?,?,'test-pack-v1',?,?,?)
            """, (pack_id,player,key,now,label,design))
            db.execute("INSERT INTO pack_drops VALUES(?,?)", (pack_id,drop_id))
            ids.append(pack_id)
        return ids


def install_pack_tester(app, store, identify, event):
    @app.post("/api/v1/test-packs/{batch}")
    async def spawn(batch: UUID, request: Request, player: str = Depends(identify)):
        if await request.body():
            raise HTTPException(422, "Test packs take no reward fields")
        return await run_in_threadpool(issue, store, player, batch, event)


def install_pilot_packs(app,store,identify):
    @app.get("/api/v1/pilot/packs")
    def availability(player: str=Depends(identify),event=Depends(selected_event)):
        if not event:
            return {"claimed":False}
        with store.connect() as db:
            key=f"test-pack-v1/{player}/{event['id']}/0"
            return {"claimed":bool(db.execute("SELECT 1 FROM packs WHERE awardKey=?",(key,)).fetchone())}

    @app.post("/api/v1/pilot/packs")
    async def claim(request: Request,player: str=Depends(identify),event=Depends(selected_event)):
        if await request.body():
            raise HTTPException(422,"The pilot batch is assigned by the server")
        return await run_in_threadpool(issue,store,player,None,event,pilot=True)
