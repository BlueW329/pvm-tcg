"""Only claimants and event reviewers may read evidence."""
from typing import Literal
from fastapi import Depends, HTTPException, Query
from fastapi.responses import FileResponse

from backend import discovery,events,evidence
from backend.claims import access,scope,fetch,duplicates,name


def install_views(app,store,identify):
    @app.get("/api/v1/claims")
    def listing(view:Literal["mine","queue","history"]="mine",offset:int=Query(0,ge=0),
                actor:str=Depends(identify),event=Depends(scope)):
        with store.connect() as db:
            admin,reviewer=access(db,event,actor)
            if view!="mine" and not reviewer:
                raise HTTPException(403,"Drop Verifier required")
            member=db.execute("SELECT 1 FROM registrations WHERE playerId=? AND eventId=?",
                              (actor,event["id"])).fetchone()
            # Show the oldest actionable claims first. Escalations remain in the
            # admin queue until an organiser decides or requests more evidence.
            waiting="status IN ('pending','escalated')" if admin else "status='pending'"
            where={"mine":"playerId=?","queue":waiting,"history":"1"}[view]
            args=[event["id"]]+([actor] if view=="mine" else [])
            order="ASC" if view=="queue" else "DESC"
            # Fetch one extra row for pagination. Images are loaded separately so
            # opening a queue never downloads a page of full screenshots.
            rows=db.execute(f"""SELECT id,item,quantity,occurredAt,submittedAt,status,playerId,packId,
                (SELECT name FROM encounters WHERE encounter_id=encounterId) AS boss,
                EXISTS(SELECT 1 FROM award_reversals ar WHERE ar.packId=drop_claims.packId) AS revoked
                FROM drop_claims WHERE eventId=? AND {where} ORDER BY rowid {order} LIMIT 21 OFFSET ?""",
                (*args,offset)).fetchall()
            items=[dict(r,player=name(db,r["playerId"]),duplicate=bool(duplicates(db,r["id"]))) for r in rows[:20]]
            count=db.execute("SELECT count(*) FROM drop_claims WHERE eventId=? AND "+waiting,
                             (event["id"],)).fetchone()[0] if reviewer else 0
            bosses = dict(db.execute("SELECT encounter_id,name FROM encounters ORDER BY name"))
            if not db.execute("""SELECT 1 FROM paired_events WHERE event=?
                    AND json_extract(rules,'$.version')=?""", (event["id"], discovery.VERSION)).fetchone():
                bosses.pop(discovery.EXTRA, None)
            return dict(event=event,admin=admin,reviewer=reviewer,registered=bool(member),now=events.now(),
                        items=items,more=len(rows)>20,waiting=count,
                        bosses=bosses)

    @app.get("/api/v1/claims/detail/{key}")
    def detail(key:str,actor:str=Depends(identify),event=Depends(scope)):
        with store.connect() as db:
            row=fetch(db,event,key,actor)
            admin,reviewer=access(db,event,actor)
            images=db.execute("SELECT id,bytes,format,removed FROM drop_evidence WHERE claimId=? ORDER BY rowid",(key,))
            history=db.execute("""SELECT actorName,action,created,reason FROM drop_actions
                WHERE claimId=? ORDER BY id""",(key,))
            # Warn claimants about a match without exposing another player's
            # submission ID. Only reviewers can follow links across claims.
            matches=duplicates(db,key)
            revoked=db.execute("SELECT reversedAt,reason FROM award_reversals WHERE packId=?",(row["packId"],)).fetchone()
            team=db.execute("SELECT team FROM registrations WHERE eventId=? AND playerId=?",
                            (event["id"],row["playerId"])).fetchone()[0]
            return dict(row,player=name(db,row["playerId"]),team=team,mine=row["playerId"]==actor,
                        canReview=reviewer and (row["status"]=="pending" or (admin and row["status"]=="escalated")),
                        images=list(map(dict,images)),history=list(map(dict,history)),
                        duplicate=bool(matches),matches=matches if reviewer else [],revoked=dict(revoked) if revoked else None)

    @app.get("/api/v1/claims/image/{key}/{image}")
    def image_file(key:str,image:str,original:bool=False,actor:str=Depends(identify),event=Depends(scope)):
        with store.connect() as db:
            fetch(db,event,key,actor)
            # Bind the file ID to the authorized claim and honour removal immediately,
            # even if a failed disk deletion needs a retry.
            file=db.execute("SELECT id,format FROM drop_evidence WHERE id=? AND claimId=? AND removed IS NULL",
                            (image,key)).fetchone()
            if not file:
                raise HTTPException(404,"Evidence unavailable")
            path=evidence.files(store,file[0])[0 if original else 1]
            if not path.is_file():
                raise HTTPException(410,"Evidence file missing")
            return FileResponse(path,media_type="application/octet-stream" if original else "image/jpeg",
                                filename=(image+"."+file[1].lower()) if original else None,
                                headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})
