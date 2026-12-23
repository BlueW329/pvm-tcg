"""Read-only event history. Use the original ledgers, including reversed awards."""
import json
from typing import Literal

from fastapi import Depends, HTTPException, Query, Response

from backend import collector, paired
from backend.competition import authorize
from backend.events import organizer, selected_event


# One row per decision, pack reversal or swap. An undone swap shows both times.
# The reason/actor for an undo comes from its actual foreign key, never a guess
# based on matching timestamps or the original collector's current ban status.
HISTORY = """
WITH names AS (
    SELECT p.id, coalesce(v.name,p.id) AS name FROM players p
    LEFT JOIN characters c ON c.playerId=p.id AND c.id IN (SELECT characterId FROM verified_names)
    LEFT JOIN verified_names v ON v.characterId=c.id
), entries(kind,ref,changed,created,actor,reason,a,b,x,y,ban,pack) AS (
    SELECT CASE WHEN a.offer IS NULL THEN 'forge' WHEN a.undone IS NULL THEN 'trade' ELSE 'undo' END,
           'team-'||a.id,coalesce(a.undone,a.created),a.created,a.moderator,a.reason,
           a.actor,o.proposer,a.output,NULL,NULL,NULL
    FROM team_actions a JOIN events ev ON ev.id=a.event LEFT JOIN team_offers o ON o.id=a.offer
    WHERE ev.start=:start AND ev.end=:end
    UNION ALL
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
    SELECT 'release','release-'||r.event,r.releasedAt,r.releasedAt,r.actor,r.reason,r.actor,NULL,NULL,NULL,NULL,NULL
    FROM joker_releases r JOIN events ev ON ev.id=r.event WHERE ev.start=:start AND ev.end=:end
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
    EXISTS (SELECT 1 FROM team_actions z WHERE e.ref='team-'||z.id
            AND (:trace IN (z.src,z.dst,z.output) OR :trace IN (SELECT value FROM json_each(z.inputs))))
    OR :q='' OR instr(lower(na.name),lower(:q)) OR instr(lower(nb.name),lower(:q))
    OR instr(lower(nm.name),lower(:q)) OR instr(lower(e.reason),lower(:q))
    OR instr(lower(em.fromTeam),lower(:q)) OR instr(lower(em.toTeam),lower(:q)) OR instr(lower(m.fromTeam),lower(:q)) OR instr(lower(m.toTeam),lower(:q))
    OR :q IN (e.a,e.b,e.actor,e.x,e.y,e.pack,CAST(e.ref AS TEXT))
    OR EXISTS (SELECT 1 FROM card_copies c JOIN card_designs d USING(design_id)
               JOIN names n ON n.id=c.owner_id
               WHERE (c.copy_id IN (e.x,e.y) OR (e.kind='pack' AND c.packId=e.pack))
               AND (:q IN (c.copy_id,c.packId,c.owner_id) OR instr(lower(n.name),lower(:q))
                    OR ((d.kind<>'joker' OR NOT :sealedJokers) AND instr(lower(d.title),lower(:q)))))
)
ORDER BY julianday(e.changed) DESC,e.changed DESC,e.kind,e.ref DESC LIMIT 26 OFFSET :offset
"""


def _scrub_audit_card(card, conceal):
    item = dict(card)
    kind = item.pop("kind", None)
    if conceal and collector.is_joker(item.get("designId"), kind):
        item["title"] = collector.SEALED_TITLE
        item["number"] = 0
        item["sealed"] = True
        if "designId" in item:
            item["designId"] = collector.SEALED_DESIGN_ID
        if "slot" in item:
            item["slot"] = 0
    return item


def history(db, event, kind, query, offset, original="", *, conceal_jokers=False):
    sealed_packs = collector.sealed_personal_packs(db)
    any_sealed = conceal_jokers or bool(sealed_packs)
    rows = db.execute(HISTORY, dict(event,kind=kind,q=query.strip(),trace=original,
                                    offset=offset,sealedJokers=int(any_sealed))).fetchall()
    results = []
    for row in rows[:25]:
        entry = dict(row)
        if entry["kind"]=="assignment":
            entry["kind"]="move"
        entry["credits"] = []
        entry["cards"] = []
        if str(entry["ref"]).startswith("team-"):
            op = db.execute("SELECT * FROM team_actions WHERE id=?", (entry["ref"][5:],)).fetchone()
            ids = json.loads(op["inputs"])
            if op["output"]:
                ids.append(op["output"])
            entry.update(teamAction=True, first=op["src"],second=op["dst"],recipe=op["recipe"],
                         output=op["output"],undone=op["undone"])
            if op["undone"] and op["offer"]:
                entry["credits"] = [op["src"],op["dst"]]
            for uid in ids:
                card = db.execute("""SELECT copyId,packId,contributor AS collectorId,
                    collector,title,material,number,kind,reversedAt IS NOT NULL AS revoked
                    FROM team_inventory WHERE copyId=?""", (uid,)).fetchone()
                if card:
                    entry["cards"].append(_scrub_audit_card(card, conceal_jokers))
            results.append(entry)
            continue
        if row["kind"] == "undo":
            recipients = db.execute("SELECT playerId FROM trade_credits WHERE tradeId=?", (row["ref"],))
            entry["credits"] = [row["first"] if p==row["a"] else row["second"] for p, in recipients]
        if entry["kind"] not in ("ban","move","release"):
            cards = db.execute("""
                SELECT c.copy_id AS copyId,c.packId,c.owner_id AS collectorId,
                       coalesce(v.name,c.owner_id) AS collector,d.title,d.material,d.number,d.kind,
                       r.packId IS NOT NULL AS revoked
                FROM card_copies c JOIN card_designs d USING(design_id)
                LEFT JOIN characters ch ON ch.playerId=c.owner_id AND ch.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names v ON v.characterId=ch.id
                LEFT JOIN award_reversals r ON r.packId=c.packId
                WHERE c.copy_id IN (:x,:y) OR (:kind='pack' AND c.packId=:pack)
                ORDER BY c.copy_id IS :x DESC,c.slot
            """, entry)
            entry["cards"] = [_scrub_audit_card(c, conceal_jokers or c["packId"] in sealed_packs) for c in cards]
        results.append(entry)
    return dict(entries=results, more=len(rows)>25)


def install_audit(app, store, identify, event):
    @app.get("/api/v1/competition/audit")
    def audit(actor: str=Depends(identify), event=Depends(selected_event), q: str=Query("",max_length=100),
              kind: Literal["","ban","pack","trade","undo","move","forge","release"]="",
              offset: int=Query(0,ge=0,le=2147483647)):
        with store.connect() as db:
            authorize(db,actor,event)
            dual = paired.enabled(db, event)
            conceal = bool(dual and event and event.get("id") and not collector.jokers_released(db, event["id"]))
            if dual:
                paired.inventory(db, store.path)
                original = q.strip()
                q = paired.personal_reference(db, event, original) or original
            result = history(db,event,kind,q,offset,original if dual else q, conceal_jokers=conceal)
            if dual:
                for entry in result["entries"]:
                    if entry["kind"] == "pack":
                        cards = db.execute("""SELECT copyId,packId,contributor AS collectorId,
                            collector,title,material,number,kind,1 AS revoked FROM team_inventory
                            WHERE personal=? AND eventId=? ORDER BY position""", (entry["pack"],event["id"]))
                        entry["cards"].extend(_scrub_audit_card(c, conceal) for c in cards)
            return result

    @app.get("/api/v1/admin/cards/{copy_id}")
    def inspect_copy(copy_id: str, response: Response, actor: str=Depends(identify),
                     event=Depends(selected_event)):
        # Admins can inspect all-time personal copies before an event is configured.
        with store.connect() as db:
            if event:
                authorize(db,actor,event)
            else:
                organizer(db,actor)
            row=db.execute("""
                SELECT c.copy_id AS copyId,c.design_id AS designId,d.title,d.number,
                       d.material,d.slot,c.packId,p.earnedAt,c.obtained_at AS obtainedAt,
                       c.owner_id AS collectorId,v.name AS collector,
                       c.current_owner_id AS ownerId,w.name AS owner,
                       p.event AS recordedEvent,e.id AS eventId,e.name AS eventName,
                       r.reversedAt,EXISTS(SELECT 1 FROM competition_bans b WHERE b.playerId=?
                           AND p.earnedAt>=b.starts AND p.earnedAt<b.ends) AS restricted
                FROM card_copies c JOIN card_designs d USING(design_id)
                JOIN packs p ON p.id=c.packId
                LEFT JOIN characters a ON a.playerId=c.owner_id AND a.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names v ON v.characterId=a.id
                LEFT JOIN characters h ON h.playerId=c.current_owner_id AND h.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names w ON w.characterId=h.id
                LEFT JOIN award_reversals r ON r.packId=p.id
                LEFT JOIN registrations reg ON reg.playerId=c.owner_id AND reg.eventId IN
                    (SELECT id FROM events WHERE start<=p.earnedAt AND end>p.earnedAt)
                LEFT JOIN events e ON e.id=reg.eventId
                WHERE c.copy_id=?
            """,(actor,copy_id)).fetchone()
            if not row and paired.enabled(db, event):
                paired.inventory(db, store.path)
                row = db.execute("""SELECT copyId,designId,title,number,material,slot,packId,
                    earnedAt,obtainedAt,contributor AS collectorId,collector,ownerId,ownerId AS owner,
                    recordedEvent,eventId,eventName,reversedAt,personal AS personalPackId,consumedBy,reforged,1 AS teamCopy,0 AS restricted
                    FROM team_inventory WHERE eventId=? AND copyId=?""", (event["id"],copy_id)).fetchone()
            if not row:
                raise HTTPException(404,"Card UID not found")
            if row["restricted"]:
                raise HTTPException(403,"Competition access revoked")
            result=dict(row)
            del result["restricted"]
            if event and not event.get("id") and event["start"]<=row["earnedAt"]<event["end"]:
                result["eventName"]=result["eventName"] or event["name"]
            inputs = list(db.execute("SELECT ingredient FROM forge_inputs WHERE output=?", (copy_id,)))
            if result.get("teamCopy") and result["reforged"]:
                result["ingredients"] = json.loads(db.execute("SELECT inputs FROM team_actions WHERE output=?",
                                                              (copy_id,)).fetchone()[0])
            if inputs:
                result["ingredients"] = [r[0] for r in inputs]
            consumed = db.execute("SELECT output FROM consumed_cards WHERE ingredient=?", (copy_id,)).fetchone()
            if consumed:
                result["consumedBy"] = consumed[0]
            if row["reversedAt"] or consumed:
                result.update(owner=None,ownerId=None)
            sealed_packs = collector.sealed_personal_packs(db)
            conceal_card = (
                (result.get("teamCopy") and event and event.get("id")
                 and not collector.jokers_released(db, event["id"]))
                or (result.get("packId") in sealed_packs)
            )
            if conceal_card and collector.is_joker(result.get("designId")):
                result.update(
                    designId=collector.SEALED_DESIGN_ID,
                    title=collector.SEALED_TITLE,
                    number=0,
                    slot=0,
                    sealed=True,
                )
            response.headers["Cache-Control"]="no-store"
            return result
