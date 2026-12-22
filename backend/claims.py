"""Event-scoped manual drop intake. Only review can call the award service."""
from datetime import datetime,timedelta
from typing import Literal
import json

from fastapi import Depends, HTTPException, Request
from pydantic import Field,ValidationError

from backend import events,evidence
from backend.competition import banned
from backend.draws import STANDARD_V1


class Upload(events.Input):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: int = Field(ge=0)
    encounter: str = Field(min_length=1,max_length=100)
    item: str = Field(min_length=1,max_length=120)
    quantity: int = Field(ge=1,le=1_000_000_000)
    occurredAt: str = Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
    notes: str = Field(max_length=500,default="")


class Decision(events.Input):
    action: Literal["approve","reject","request","escalate"]
    revision: int = Field(ge=1)
    reason: str = Field(max_length=500,default="")
    acknowledge: bool = False


def scope(event=Depends(events.selected_event)):
    if not event or not event.get("id"):
        raise HTTPException(409,"Choose a website event")
    return event


def name(db,player):
    row=db.execute("""SELECT v.name FROM characters c JOIN verified_names v ON v.characterId=c.id
                      WHERE c.playerId=?""",(player,)).fetchone()
    return row[0] if row else player


def log(db,event,actor,action,reason="",claim=None,target=None,**details):
    db.execute("""INSERT INTO drop_actions(eventId,actor,actorName,action,created,reason,claimId,target,details)
                  VALUES(?,?,?,?,?,?,?,?,?)""",
               (event["id"],actor,name(db,actor),action,events.now(),reason,claim,target,json.dumps(details)))


def access(db,event,actor):
    if banned(db,actor,event):
        raise HTTPException(403,"Event access revoked")
    admin=bool(db.execute("SELECT 1 FROM competition_admins WHERE playerId=?",(actor,)).fetchone())
    verifier=admin or bool(db.execute("SELECT 1 FROM drop_verifiers WHERE eventId=? AND playerId=?",
                                    (event["id"],actor)).fetchone())
    return admin,verifier


def eligible(db,event,player):
    row=db.execute("""SELECT c.id FROM registrations r JOIN characters c ON c.playerId=r.playerId
        JOIN verified_names v ON v.characterId=c.id WHERE r.eventId=? AND r.playerId=?""",
        (event["id"],player)).fetchone()
    if not row or banned(db,player,event):
        raise HTTPException(403,"An eligible registered character is required")
    return row[0]


def duplicates(db,key):
    return [r[0] for r in db.execute("""SELECT DISTINCT b.claimId FROM drop_evidence a
        JOIN drop_evidence b ON a.digest=b.digest AND a.claimId<>b.claimId
        JOIN drop_claims x ON x.id=a.claimId JOIN drop_claims y ON y.id=b.claimId
        WHERE a.claimId=? AND x.eventId=y.eventId""",(key,))]


def fetch(db,event,key,actor,review=False):
    admin,verifier=access(db,event,actor)
    row=db.execute("SELECT * FROM drop_claims WHERE id=? AND eventId=?",(key,event["id"])).fetchone()
    if not row or (not verifier and row["playerId"]!=actor):
        raise HTTPException(404,"Unknown submission")
    if review and (not verifier or (row["status"]=="escalated" and not admin)):
        raise HTTPException(403,"Reviewer permission required")
    return row


def save_upload(store,event,actor,raw,images):
    try:
        body=Upload.model_validate_json(raw)
        datetime.strptime(body.occurredAt,"%Y-%m-%dT%H:%M:%SZ")
    except (ValidationError,ValueError):
        raise HTTPException(422,"Check the drop details and UTC time") from None
    with evidence.stage(store,images) as staged, store.connect(write=True) as db:
        character=eligible(db,event,actor)
        now=events.now()
        if not event["start"]<=body.occurredAt<event["end"] or body.occurredAt>now:
            raise HTTPException(422,"Drop must already have happened within this event")
        if not db.execute("SELECT 1 FROM encounters WHERE encounter_id=?",(body.encounter,)).fetchone():
            raise HTTPException(422,"Choose an encounter from the list")
        if body.revision:
            row=fetch(db,event,body.id,actor)
            if row["playerId"]!=actor or row["status"]!="requested" or row["revision"]!=body.revision:
                raise HTTPException(409,"This submission is no longer awaiting evidence")
            if any(row[k]!=v for k,v in (("encounterId",body.encounter),("item",body.item),
                                          ("quantity",body.quantity),("occurredAt",body.occurredAt))):
                raise HTTPException(409,"Evidence must match the original drop")
            db.execute("UPDATE drop_claims SET status='pending',revision=revision+1 WHERE id=?",(body.id,))
        else:
            if datetime.fromisoformat(now)>=datetime.fromisoformat(event["end"])+timedelta(hours=12):
                raise HTTPException(409,"Submission grace period has ended")
            if db.execute("SELECT 1 FROM drop_claims WHERE id=?",(body.id,)).fetchone():
                raise HTTPException(409,"Already submitted. Check My submissions.")
            db.execute("""INSERT INTO drop_claims(id,eventId,playerId,characterId,encounterId,item,
                quantity,occurredAt,submittedAt,notes,status) VALUES(?,?,?,?,?,?,?,?,?,?,'pending')""",
                (body.id,event["id"],actor,character,body.encounter,body.item,body.quantity,
                 body.occurredAt,now,body.notes))
        if len(set(s[1] for s in staged))!=len(staged) or any(db.execute(
                "SELECT 1 FROM drop_evidence WHERE claimId=? AND digest=?",(body.id,s[1])).fetchone() for s in staged):
            raise HTTPException(409,"Identical screenshot already attached to this submission")
        db.executemany("INSERT INTO drop_evidence(id,claimId,digest,bytes,format) VALUES(?,?,?,?,?)",
                       [(k,body.id,h,n,f) for k,h,n,f in staged])
        duplicate=bool(duplicates(db,body.id))
        log(db,event,actor,"evidence added" if body.revision else "submitted",body.notes,body.id,
            images=[s[0] for s in staged],duplicate=duplicate)
        return dict(id=body.id,duplicate=duplicate)


def decide(store,event,actor,key,body):
    # BEGIN IMMEDIATE covers the current role, revision, duplicate check, grant and log.
    with store.connect(write=True) as db:
        row=fetch(db,event,key,actor,True)
        if row["revision"]!=body.revision or row["status"] not in ("pending","escalated"):
            raise HTTPException(409,"Already reviewed or changed. Refresh the queue.")
        action=body.action
        state=dict(approve="approved",reject="rejected",request="requested",escalate="escalated")[action]
        if state==row["status"] or (action!="approve" and not body.reason):
            raise HTTPException(422,"Choose a new decision and enter a reason")
        pack=None
        if action=="approve":
            player=row["playerId"]
            if eligible(db,event,player)!=row["characterId"]:
                raise HTTPException(409,"Character changed")
            if duplicates(db,key) and not body.acknowledge:
                raise HTTPException(409,"Identical screenshot found. Review the matching claims and acknowledge.")
            boss=db.execute("SELECT name FROM encounters WHERE encounter_id=?",(row["encounterId"],)).fetchone()[0]
            drop=dict(source="Manual verification",sourceId=key,characterId=row["characterId"],
                      itemId=row["item"],quantity=row["quantity"],encounter=boss,
                      occurredAt=row["occurredAt"],receivedAt=row["submittedAt"])
            pack=store.accept(drop,evidence="screenshot",rule=STANDARD_V1,
                              encounter_id=row["encounterId"],transaction=db)["id"]
            db.execute("UPDATE drop_claims SET status=?,reviewer=?,reviewerName=?,reviewedAt=?,packId=?,revision=revision+1 WHERE id=?",
                       (state,actor,name(db,actor),events.now(),pack,key))
        else:
            db.execute("UPDATE drop_claims SET status=?,revision=revision+1 WHERE id=?",(state,key))
        log(db,event,actor,state,body.reason,key,row["playerId"],pack=pack,acknowledged=body.acknowledge)
        return dict(status=state,packId=pack)


def install_claims(app,store,identify):
    from backend.claim_views import install_views
    from backend.claim_admin import install_admin
    install_views(app,store,identify)
    install_admin(app,store,identify)

    @app.post("/api/v1/claims/upload")
    async def upload(request:Request,actor:str=Depends(identify),event=Depends(scope)):
        with store.connect() as db:
            eligible(db,event,actor)
        return await evidence.multipart(request,lambda raw,images:save_upload(store,event,actor,raw,images))

    @app.post("/api/v1/claims/{key}/review")
    def review(key:str,body:Decision,actor:str=Depends(identify),event=Depends(scope)):
        return decide(store,event,actor,key,body)
