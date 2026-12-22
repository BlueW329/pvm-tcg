"""Team-scoped review of local awards. Only the operator can grant roles."""
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.accounts import normalize
from backend.events import selected_event
from backend.competition import plan, unwind, banned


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
        raise HTTPException(403,"Use the competition audit for website events")
    if banned(db,player,event):
        raise HTTPException(403,"Competition access revoked")
    row = db.execute("""
        SELECT m.teamId FROM team_moderators m
        JOIN players p ON p.id=m.playerId AND p.teamId=m.teamId WHERE p.id=?
    """, (player,)).fetchone()
    if not row:
        raise HTTPException(403, "Team moderator access required")
    return row[0]


class Correction(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, strict=True)
    reason: str = Field(min_length=1, max_length=500)


def install_moderation(app, store, identify, event=None):
    @app.get('/api/v1/moderation/awards')
    def awards(q: str = Query('', max_length=100), player: str = Depends(identify),event=Depends(selected_event)):
        with store.connect() as db:
            team = moderator_team(db, player, event)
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
                WHERE m.teamId=:team AND (
                    :q='' OR p.id=:q OR p.playerId=:q OR v.name=:q
                    OR EXISTS (SELECT 1 FROM pack_drops pd JOIN drops d ON d.id=pd.dropId
                               WHERE pd.packId=p.id AND d.sourceId=:q)
                    OR EXISTS (SELECT 1 FROM card_copies cc WHERE cc.packId=p.id AND cc.copy_id=:q)
                )
                ORDER BY p.rowid DESC LIMIT 50
            """, {'team':team, 'q':q.strip()})
            results = []
            for row in rows:
                drops = db.execute("""
                    SELECT d.source,d.sourceId,d.itemId,d.quantity,d.encounter,d.occurredAt,
                           d.receivedAt,d.evidence FROM pack_drops pd JOIN drops d ON d.id=pd.dropId
                    WHERE pd.packId=? ORDER BY d.id
                """, (row['id'],))
                copies = db.execute("""
                    SELECT copy_id AS copyId, design_id AS designId FROM card_copies
                    WHERE packId=? ORDER BY slot
                """, (row['id'],))
                results.append(dict(row, drops=list(map(dict, drops)), copies=list(map(dict, copies))))
            return results

    @app.post('/api/v1/moderation/awards/{pack_id}/reverse')
    def reverse(pack_id: str, body: Correction, player: str = Depends(identify),event=Depends(selected_event)):
        # Serialize with opening and role changes. Never trust a client-supplied team or actor.
        with store.connect(write=True) as db:
            team = moderator_team(db, player, event)
            pack = db.execute("""
                SELECT p.id FROM packs p JOIN players m ON m.id=p.playerId
                WHERE p.id=? AND m.teamId=?
            """, (pack_id, team)).fetchone()
            if not pack:
                raise HTTPException(404, "Award not found")
            now = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            result = db.execute("""
                INSERT INTO award_reversals(packId,actor,teamId,reversedAt,reason)
                VALUES(?,?,?,?,?) ON CONFLICT(packId) DO NOTHING
            """, (pack_id, player, team, now, body.reason))
            if not result.rowcount:
                raise HTTPException(409, "Award already reversed")
            copies = db.execute("SELECT copy_id FROM card_copies WHERE packId=?", (pack_id,))
            unwind(db, plan(db,[r[0] for r in copies]), pack=pack_id)
            return {'id':pack_id, 'state':'reversed', 'reversedAt':now}
