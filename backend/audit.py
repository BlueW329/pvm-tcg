"""Read-only event history. Use the original ledgers, including reversed awards."""
from typing import Literal

from fastapi import Depends, Query

from backend.competition import authorize
from backend.events import selected_event


# One row per decision, pack reversal or swap. An undone swap shows both times.
# The reason/actor for an undo comes from its actual foreign key, never a guess
# based on matching timestamps or the original collector's current ban status.
HISTORY = """
WITH names AS (
    SELECT p.id, coalesce(v.name,p.id) AS name FROM players p
    LEFT JOIN characters c ON c.playerId=p.id AND c.id IN (SELECT characterId FROM verified_names)
    LEFT JOIN verified_names v ON v.characterId=c.id
), entries(kind,ref,changed,created,actor,reason,a,b,x,y,ban,pack) AS (
    SELECT 'ban',id,created,created,actor,reason,playerId,NULL,NULL,NULL,id,NULL
    FROM competition_bans WHERE starts=:start AND ends=:end
    UNION ALL
    SELECT 'move',id,created,created,actor,reason,playerId,NULL,NULL,NULL,NULL,NULL
    FROM team_moves WHERE starts=:start AND ends=:end
    UNION ALL
    SELECT 'assignment',m.id,m.created,m.created,m.actor,m.reason,m.playerId,NULL,NULL,NULL,NULL,NULL
    FROM event_moves m JOIN events ev ON ev.id=m.eventId WHERE ev.start=:start AND ev.end=:end
    UNION ALL
    SELECT 'pack',p.id,r.reversedAt,p.earnedAt,r.actor,r.reason,p.playerId,NULL,NULL,NULL,NULL,p.id
    FROM award_reversals r JOIN packs p ON p.id=r.packId
    WHERE p.earnedAt>=:start AND p.earnedAt<:end
    UNION ALL
    SELECT CASE WHEN u.tradeId IS NULL THEN 'trade' ELSE 'undo' END,
           s.id,coalesce(u.created,s.created),s.created,coalesce(b.actor,r.actor),
           coalesce(b.reason,r.reason),s.a,s.b,s.x,s.y,u.banId,u.reversedPack
    FROM trade_swaps s LEFT JOIN trade_undo u ON u.tradeId=s.id
    LEFT JOIN competition_bans b ON b.id=u.banId
    LEFT JOIN award_reversals r ON r.packId=u.reversedPack
    WHERE s.starts=:start AND s.ends=:end
)
SELECT e.*,na.name AS first,nb.name AS second,nm.name AS moderator,coalesce(m.fromTeam,em.fromTeam) AS fromTeam,coalesce(m.toTeam,em.toTeam) AS toTeam
FROM entries e JOIN names na ON na.id=e.a LEFT JOIN names nb ON nb.id=e.b
LEFT JOIN names nm ON nm.id=e.actor
LEFT JOIN team_moves m ON e.kind='move' AND e.ref=m.id
LEFT JOIN event_moves em ON e.kind='assignment' AND e.ref=em.id
WHERE ((:kind='move' AND e.kind='assignment') OR :kind='' OR e.kind=:kind) AND (
    :q='' OR instr(lower(na.name),lower(:q)) OR instr(lower(nb.name),lower(:q))
    OR instr(lower(nm.name),lower(:q)) OR instr(lower(e.reason),lower(:q))
    OR instr(lower(em.fromTeam),lower(:q)) OR instr(lower(em.toTeam),lower(:q)) OR instr(lower(m.fromTeam),lower(:q)) OR instr(lower(m.toTeam),lower(:q))
    OR :q IN (e.a,e.b,e.actor,e.x,e.y,e.pack,CAST(e.ref AS TEXT))
    OR EXISTS (SELECT 1 FROM card_copies c JOIN card_designs d USING(design_id)
               JOIN names n ON n.id=c.owner_id
               WHERE (c.copy_id IN (e.x,e.y) OR (e.kind='pack' AND c.packId=e.pack))
               AND (:q IN (c.copy_id,c.packId,c.owner_id) OR instr(lower(n.name),lower(:q))
                    OR instr(lower(d.title),lower(:q))))
)
ORDER BY julianday(e.changed) DESC,e.changed DESC,e.kind,e.ref DESC LIMIT 26 OFFSET :offset
"""


def history(db, event, kind, query, offset):
    rows = db.execute(HISTORY, dict(event,kind=kind,q=query.strip(),offset=offset)).fetchall()
    results = []
    for row in rows[:25]:
        entry = dict(row)
        if entry["kind"]=="assignment":
            entry["kind"]="move"
        entry["credits"] = []
        entry["cards"] = []
        if row["kind"] == "undo":
            recipients = db.execute("SELECT playerId FROM trade_credits WHERE tradeId=?", (row["ref"],))
            entry["credits"] = [row["first"] if p==row["a"] else row["second"] for p, in recipients]
        if entry["kind"] not in ("ban","move"):
            cards = db.execute("""
                SELECT c.copy_id AS copyId,c.packId,c.owner_id AS collectorId,
                       coalesce(v.name,c.owner_id) AS collector,d.title,d.material,d.number,
                       r.packId IS NOT NULL AS revoked
                FROM card_copies c JOIN card_designs d USING(design_id)
                LEFT JOIN characters ch ON ch.playerId=c.owner_id AND ch.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names v ON v.characterId=ch.id
                LEFT JOIN award_reversals r ON r.packId=c.packId
                WHERE c.copy_id IN (:x,:y) OR (:kind='pack' AND c.packId=:pack)
                ORDER BY c.copy_id IS :x DESC,c.slot
            """, entry)
            entry["cards"] = list(map(dict,cards))
        results.append(entry)
    return dict(entries=results, more=len(rows)>25)


def install_audit(app, store, identify, event):
    @app.get("/api/v1/competition/audit")
    def audit(actor: str=Depends(identify), event=Depends(selected_event), q: str=Query("",max_length=100),
              kind: Literal["","ban","pack","trade","undo","move"]="",
              offset: int=Query(0,ge=0,le=2147483647)):
        with store.connect() as db:
            authorize(db,actor,event)
            return history(db,event,kind,q,offset)
