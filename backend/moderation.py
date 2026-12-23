"""Team-scoped review of local awards. Only the operator can grant roles."""
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend import collector, paired, team_actions
from backend.accounts import normalize
from backend.events import selected_event
from backend.league import settle_before_correction
from backend.competition import plan, unwind, banned, authorize


def set_role(store, name, role):
    if role not in ('member', 'moderator', 'admin'):
        raise ValueError('Unknown team role')
    with store.connect(write=True) as db:
        player = db.execute("""
            SELECT p.id,p.teamId FROM players p
            JOIN characters c ON c.playerId=p.id
            JOIN verified_names v ON v.characterId=c.id WHERE v.name=?
        """, (normalize(name),)).fetchone()
        if not player:
            raise ValueError('No verified character')
        db.execute("DELETE FROM team_moderators WHERE playerId=?", (player['id'],))
        db.execute("DELETE FROM competition_admins WHERE playerId=?", (player['id'],))
        if role == 'admin':
            db.execute("INSERT INTO competition_admins VALUES(?)", (player['id'],))
        if role in ('moderator','admin'):
            db.execute("INSERT INTO team_moderators(playerId,teamId) VALUES(?,?)", tuple(player))


def moderator_team(db, player, event):
    if event and event.get("id"):
        authorize(db,player,event)
        return None
    if banned(db,player,event):
        raise HTTPException(403,"Competition access revoked")
    row = db.execute("""
        SELECT m.teamId FROM team_moderators m
        JOIN players p ON p.id=m.playerId AND p.teamId=m.teamId WHERE p.id=?
    """, (player,)).fetchone()
    if not row:
        raise HTTPException(403, "Team moderator access required")
    return row[0]


# Review and reversal use the same event, interval and registration filter.
SCOPE = """((:key IS NULL AND m.teamId=:team) OR
    (:key IS NOT NULL AND p.earnedAt>=:start AND p.earnedAt<:end AND EXISTS
        (SELECT 1 FROM registrations r WHERE r.eventId=:key AND r.playerId=p.playerId)))"""


def award_scope(team,event):
    window=event or {}
    return dict(team=team,key=window.get("id"),start=window.get("start"),end=window.get("end"))


class Correction(BaseModel):
    impact: dict | None = None
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, strict=True)
    reason: str = Field(min_length=1, max_length=500)


def install_moderation(app, store, identify, event=None):
    @app.get('/api/v1/moderation/awards')
    def awards(q: str = Query('', max_length=100), player: str = Depends(identify),event=Depends(selected_event)):
        with store.connect() as db:
            team = moderator_team(db, player, event)
            scope = award_scope(team,event)
            dual = paired.enabled(db, event)
            if dual:
                paired.inventory(db, store.path)
                q = paired.personal_reference(db, event, q.strip())
            rows = db.execute("""
                SELECT p.id,p.playerId,p.earnedAt,p.openedAt,p.event,p.rule,
                       COALESCE(v.name,p.playerId) AS collector,
                       r.actor,r.reversedAt,r.reason,coalesce(av.name,r.actor) AS actorName
                FROM packs p JOIN players m ON m.id=p.playerId
                LEFT JOIN characters c ON c.playerId=m.id AND c.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names v ON v.characterId=c.id
                LEFT JOIN award_reversals r ON r.packId=p.id
                LEFT JOIN characters ac ON ac.playerId=r.actor AND ac.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names av ON av.characterId=ac.id
                WHERE """ + SCOPE + """ AND (
                    :q='' OR p.id=:q OR p.playerId=:q OR v.name=:q
                    OR EXISTS (SELECT 1 FROM pack_drops pd JOIN drops d ON d.id=pd.dropId
                               WHERE pd.packId=p.id AND d.sourceId=:q)
                    OR EXISTS (SELECT 1 FROM card_copies cc WHERE cc.packId=p.id AND cc.copy_id=:q)
                )
                ORDER BY p.rowid DESC LIMIT 50
            """, dict(scope,q=q.strip()))
            sealed_packs = collector.sealed_personal_packs(db)
            event_jokers_sealed = bool(dual and event and event.get("id")
                                       and not collector.jokers_released(db, event["id"]))
            results = []
            for row in rows:
                drops = db.execute("""
                    SELECT d.source,d.sourceId,d.itemId,d.quantity,d.encounter,d.occurredAt,
                           d.receivedAt,d.evidence FROM pack_drops pd JOIN drops d ON d.id=pd.dropId
                    WHERE pd.packId=? ORDER BY d.id
                """, (row['id'],))
                copies = []
                for c in db.execute("""
                    SELECT copy_id AS copyId, design_id AS designId FROM card_copies
                    WHERE packId=? ORDER BY slot
                """, (row['id'],)):
                    item = dict(c)
                    if row["id"] in sealed_packs and collector.is_joker(item["designId"]):
                        item["designId"] = collector.SEALED_DESIGN_ID
                        item["sealed"] = True
                    copies.append(item)
                results.append(dict(row, drops=list(map(dict, drops)), copies=copies))
                if dual:
                    team_cards = []
                    for tc in db.execute("""SELECT copyId,designId,ownerId,packId FROM team_inventory
                        WHERE personal=? AND eventId=? ORDER BY position""", (row["id"],event["id"])):
                        item = dict(tc)
                        if event_jokers_sealed and collector.is_joker(item["designId"]):
                            item["designId"] = collector.SEALED_DESIGN_ID
                            item["sealed"] = True
                        team_cards.append(item)
                    results[-1]["teamCopies"] = team_cards
            return results

    @app.get('/api/v1/moderation/awards/{pack_id}/impact')
    def impact(pack_id: str, player: str = Depends(identify),event=Depends(selected_event)):
        with store.connect() as db:
            authorize(db,player,event)
            if not event.get("dual"):
                raise HTTPException(404,"Select a two-pack event")
            return team_actions.impact(db,event,packs=[pack_id])

    @app.post('/api/v1/moderation/awards/{pack_id}/reverse')
    def reverse(pack_id: str, body: Correction, player: str = Depends(identify),event=Depends(selected_event)):
        # Serialize with opening and role changes. Never trust a client-supplied team or actor.
        with store.connect(write=True) as db:
            team = moderator_team(db, player, event)
            pack = db.execute("""
                SELECT p.id,m.teamId FROM packs p JOIN players m ON m.id=p.playerId
                WHERE p.id=:pack AND """ + SCOPE, dict(award_scope(team,event),pack=pack_id)).fetchone()
            if not pack:
                raise HTTPException(404, "Award not found")
            settle_before_correction(db, event, player)
            if event and event.get("dual"):
                effects = team_actions.impact(db,event,packs=[pack_id])
                if body.impact is not None and body.impact != effects:
                    raise HTTPException(409,"Team inventory changed. Review the award again.")
                team_actions.correct(db,event,player,"Award "+pack_id+": "+body.reason,effects)
            now = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            result = db.execute("""
                INSERT INTO award_reversals(packId,actor,teamId,reversedAt,reason)
                VALUES(?,?,?,?,?) ON CONFLICT(packId) DO NOTHING
            """, (pack_id, player, pack["teamId"], now, body.reason))
            if not result.rowcount:
                raise HTTPException(409, "Award already reversed")
            copies = db.execute("SELECT copy_id FROM card_copies WHERE packId=?", (pack_id,))
            unwind(db, plan(db,[r[0] for r in copies]), pack=pack_id)
            return {'id':pack_id, 'state':'reversed', 'reversedAt':now}
