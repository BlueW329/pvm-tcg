"""Event-local permissions and previewed, audited batch actions."""
import hashlib
import json
from typing import Literal
from fastapi import Depends, HTTPException, Query
from pydantic import Field

from backend import events,evidence,team_actions
from backend.claims import scope,log,name,eligible
from backend.league import settle_before_correction
from backend.competition import authorize,banned,plan,unwind


class Role(events.Input):
    grant: bool
    reason: str = Field(min_length=1,max_length=500)


class Batch(events.Input):
    action: Literal["revoke","delete"]
    target: str = ""
    limit: int = Field(default=25,ge=0,le=500)
    token: str = ""
    confirmation: str = ""
    reason: str = Field(default="",max_length=500)


def approvals(db,event,target):
    """Trace active awards to the approving reviewer, even after a grant is withdrawn."""
    # The left join includes unopened packs. Revocation follows the original award
    # regardless of who holds the card today.
    return db.execute("""SELECT p.id,m.teamId,c.copy_id,p.playerId,d.id AS claimId
        FROM drop_claims d JOIN active_packs p ON p.id=d.packId JOIN players m ON m.id=p.playerId
        LEFT JOIN card_copies c ON c.packId=p.id
        WHERE d.eventId=? AND d.reviewer=? ORDER BY p.id""",(event["id"],target)).fetchall()


def deletion(db,event,limit):
    """Select whole resolved claims, oldest first, and include every file in each."""
    # The UI uses zero for all eligible claims. SQLite uses a negative LIMIT.
    # Apply the limit before joining files so a batch never splits a submission.
    if events.now()<event["end"]:
        raise HTTPException(409,"Originals are protected until the event ends")
    return db.execute("""WITH batch AS (
        SELECT c.id FROM drop_claims c WHERE c.eventId=? AND c.status IN ('approved','rejected')
        AND EXISTS(SELECT 1 FROM drop_evidence e WHERE e.claimId=c.id AND e.removed IS NULL)
        ORDER BY c.rowid LIMIT ?)
        SELECT e.id,e.claimId,e.bytes FROM drop_evidence e JOIN batch b ON b.id=e.claimId
        WHERE e.removed IS NULL ORDER BY e.id""",(event["id"],limit or -1)).fetchall()


def purge_files(store,event):
    # The durable tombstone prevents access even if deletion is interrupted.
    with store.connect(write=True) as db:
        rows=db.execute("""SELECT e.id FROM drop_evidence e JOIN drop_claims c ON c.id=e.claimId
            WHERE c.eventId=? AND e.removed IS NOT NULL AND e.purged=0""",(event["id"],)).fetchall()
        failed=0
        for row in rows:
            # A previous attempt may already have removed one file. Mark the pair
            # purged only after both paths are gone, so retrying is safe.
            try:
                for file in evidence.files(store,row[0]):
                    file.unlink(missing_ok=True)
            except OSError:
                failed+=1
                continue
            db.execute("UPDATE drop_evidence SET purged=1 WHERE id=?", (row[0],))
        return failed


def execute(store,event,actor,body):
    """Preview or commit an event-wide correction against a fresh database snapshot."""
    with store.connect(write=True) as db:
        authorize(db,actor,event)
        revoke=body.action=="revoke"
        if revoke:
            rows=approvals(db,event,body.target)
            changes=plan(db,[r["copy_id"] for r in rows if r["copy_id"]])
            summary=dict(verifier=name(db,body.target),packs=len({r["id"] for r in rows}),cards=sum(bool(r["copy_id"]) for r in rows),
                         players=len({r["playerId"] for r in rows}),trades=len(changes),
                         compensation=sum(len(c[1]) for c in changes))
            if event.get("dual"):
                summary["impact"] = team_actions.impact(db,event,packs={r["id"] for r in rows})
        else:
            rows=deletion(db,event,body.limit)
            summary=dict(images=len(rows),submissions=len({r["claimId"] for r in rows}),
                         bytes=sum(r["bytes"] for r in rows))
        # Bind the confirmation to the actor, event, selected rows and impact totals.
        # The digest detects a stale preview. Authorization is checked on every call.
        snapshot=[event["id"],actor,body.action,body.target,body.limit,summary,[tuple(r) for r in rows]]
        token=hashlib.sha256(json.dumps(snapshot).encode()).hexdigest()
        count = summary["packs"] if revoke else len(rows)
        phrase=body.action.upper()+" "+str(count)
        if not body.token:
            return dict(summary=summary,token=token,phrase=phrase,count=count)
        if not rows or token!=body.token or phrase!=body.confirmation or not body.reason:
            raise HTTPException(409,"Review a fresh preview, enter the confirmation and give a reason")
        stamp=events.now()
        if revoke:
            settle_before_correction(db, event, actor)
            if event.get("dual"):
                team_actions.correct(db,event,actor,"Verifier revocation: "+body.reason,summary["impact"])
            db.execute("DELETE FROM drop_verifiers WHERE eventId=? AND playerId=?",(event["id"],body.target))
            by_pack = {}
            for row in rows:
                by_pack.setdefault(row["id"], []).append(row)
            for group in by_pack.values():
                row = group[0]
                db.execute("INSERT INTO award_reversals VALUES(?,?,?,?,?)",
                           (row["id"],actor,row["teamId"],stamp,body.reason))
                if row["copy_id"]:
                    # Two affected cards can share a swap. Recompute from live swaps
                    # so earlier reversals in this batch cannot issue credit twice.
                    unwind(db,plan(db,[r["copy_id"] for r in group]),pack=row["id"])
                log(db,event,actor,"approval revoked",body.reason,row["claimId"],body.target,pack=row["id"])
            log(db,event,actor,"verifier approvals revoked",body.reason,target=body.target,**summary)
        else:
            db.executemany("UPDATE drop_evidence SET removed=? WHERE id=?",[(stamp,r["id"]) for r in rows])
            log(db,event,actor,"evidence deletion",body.reason,images=[r["id"] for r in rows],**{
                "submissions":summary["submissions"],"bytes":summary["bytes"]})
    # Commit the access restriction and audit entry before touching disk.
    # A crash here leaves a durable list of files for the retry endpoint.
    return dict(summary=summary,failed=0 if revoke else purge_files(store,event))


def install_admin(app,store,identify):
    @app.get("/api/v1/claims/admin")
    def admin(actor:str=Depends(identify),event=Depends(scope),offset:int=Query(0,ge=0)):
        with store.connect() as db:
            authorize(db,actor,event)
            key=event["id"]
            # Include past approvers such as an unregistered organiser. Losing access
            # must never hide an approval from the correction tools.
            candidates=db.execute("""SELECT playerId FROM registrations WHERE eventId=?
                UNION SELECT reviewer FROM drop_claims WHERE eventId=? AND reviewer IS NOT NULL""",(key,key))
            players=[]
            for (p,) in candidates:
                granted=db.execute("SELECT 1 FROM drop_verifiers WHERE eventId=? AND playerId=?",(key,p)).fetchone()
                is_admin=db.execute("SELECT 1 FROM competition_admins WHERE playerId=?",(p,)).fetchone()
                players.append(dict(id=p,name=name(db,p),granted=bool(granted),banned=banned(db,p,event),
                                    admin=bool(is_admin),approvals=len(approvals(db,event,p))))
            rows=db.execute("""SELECT * FROM drop_actions WHERE eventId=? ORDER BY id DESC LIMIT 26 OFFSET ?""",
                            (key,offset)).fetchall()
            actions=[dict(r,targetName=name(db,r["target"]) if r["target"] else None,
                          details=json.loads(r["details"])) for r in rows[:25]]
            pending=db.execute("""SELECT COUNT(*) FROM drop_evidence e JOIN drop_claims c ON c.id=e.claimId
                WHERE c.eventId=? AND e.removed IS NOT NULL AND e.purged=0""",(key,)).fetchone()[0]
            return dict(players=players,actions=actions,more=len(rows)>25,pending=pending,
                        ended=events.now()>=event["end"])

    @app.post("/api/v1/claims/role/{player}")
    def role(player:str,body:Role,actor:str=Depends(identify),event=Depends(scope)):
        with store.connect(write=True) as db:
            authorize(db,actor,event)
            # Changing a role only controls future access. Reversing past awards
            # requires the separate impact preview and explicit confirmation.
            if body.grant:
                eligible(db,event,player)
                db.execute("INSERT OR IGNORE INTO drop_verifiers VALUES(?,?)",(event["id"],player))
            else:
                db.execute("DELETE FROM drop_verifiers WHERE eventId=? AND playerId=?",(event["id"],player))
            log(db,event,actor,"verifier granted" if body.grant else "verifier removed",body.reason,target=player)
            return dict(granted=body.grant)

    @app.post("/api/v1/claims/batch")
    def batch(body:Batch,actor:str=Depends(identify),event=Depends(scope)):
        return execute(store,event,actor,body)

    @app.post("/api/v1/claims/retry-cleanup")
    def retry(actor:str=Depends(identify),event=Depends(scope)):
        with store.connect(write=True) as db:
            authorize(db,actor,event)
            log(db,event,actor,"retry evidence deletion")
        return {"failed":purge_files(store,event)}
