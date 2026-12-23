"""Operator-granted competition administration and internal one-for-one swap ledger."""
from datetime import datetime, timezone

from backend import team_actions
from backend.team_cards import team_eligible
from backend.events import selected_event, roster as event_roster, assign
from backend.league import settle_before_correction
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
        web_event = db.execute("SELECT id FROM events WHERE start=? AND end=?",
                               (event["start"], event["end"])).fetchone()
        key = web_event[0] if web_event else None
        if key and db.execute("SELECT 1 FROM paired_events WHERE event=?", (key,)).fetchone():
            raise ValueError("Competitive actions are disabled for two-pack events")
        for player, card in ((a,x),(b,y)):
            owner = db.execute(f"""
                SELECT m.teamId FROM held_cards c JOIN active_packs p ON p.id=c.packId
                JOIN players m ON m.id=c.holder
                WHERE c.copy_id=? AND c.holder=? AND p.earnedAt>=? AND p.earnedAt<?
                  AND {team_eligible("?" if key else None)}
            """, (card,player,event["start"],event["end"]) + ((key,) if key else ())).fetchone()
            if not owner:
                raise ValueError("Invalid holder or award")
            registration=db.execute("""SELECT r.team FROM events e LEFT JOIN registrations r
                    ON r.eventId=e.id AND r.playerId=? WHERE e.start=? AND e.end=?""",
                    (player,event["start"],event["end"])).fetchone()
            if registration and not registration[0]:
                raise ValueError("An event team is required")
            teams.add(registration[0] if registration else owner[0])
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
    swaps = {}
    # A forged output depends on every ingredient, even after a later trade.
    products = {r[0] for copy in revoked for r in db.execute(
        "SELECT output FROM forge_inputs WHERE ingredient=?", (copy,))}
    for copy in revoked | products:
        for row in db.execute("SELECT * FROM live_swaps WHERE x=? OR y=?", (copy,copy)):
            swaps[row["id"]] = row
    for key in sorted(swaps):
        row = swaps[key]
        pair = (row["a"],row["b"])
        window = {"start":row["starts"],"end":row["ends"]}
        recipients = [p for p in pair if p!=player and not banned(db,p,window)]
        changes.append((row["id"],recipients))
    return changes


def unwind(db, changes, *, ban=None, pack=None):
    touched = set()
    for trade_id, players in reversed(changes):
        touched.update(db.execute("SELECT x,y FROM trade_swaps WHERE id=?", (trade_id,)).fetchone())
        db.execute("INSERT INTO trade_undo VALUES(?,?,?,?)", (trade_id,ban,pack,utc()))
        db.executemany("INSERT INTO trade_credits VALUES(?,?)", [(trade_id,p) for p in players])

    # Each affected UID is repaired once, even when it moved thousands of times.
    # A later legitimate transfer supersedes a reversed payment.
    for copy in touched:
        db.execute("""
            UPDATE card_copies SET current_owner_id=coalesce((
                SELECT holder FROM (
                    SELECT id,b AS holder FROM live_swaps WHERE x=?
                    UNION ALL SELECT id,a FROM live_swaps WHERE y=?
                ) ORDER BY id DESC LIMIT 1
            ),owner_id) WHERE copy_id=?
        """,(copy,copy,copy))


def authorize(db, actor, event):
    if not event:
        raise HTTPException(409,"No competition configured")
    if banned(db,actor,event) or not db.execute(
            "SELECT 1 FROM competition_admins WHERE playerId=?", (actor,)).fetchone():
        raise HTTPException(403,"Competition admin required")


class Move(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    impact: dict | None = None
    fromTeam: str | None = Field(min_length=1)
    toTeam: str = Field(min_length=1)
    version: int = Field(ge=0)
    create: bool = False
    reason: str = Field(min_length=1,max_length=500)
    start: str
    end: str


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
        if event.get("id") and not db.execute("SELECT 1 FROM registrations WHERE eventId=? AND playerId=?",
                                              (event["id"],player)).fetchone():
            raise HTTPException(404,"Participant not registered")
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
        result = dict(name=target["name"],teamId=target["teamId"],event=event,packs=len(packs),copies=len(copies),
                      trades=len(changes),bonuses=sum(len(r) for _,r in changes))
        if event.get("dual"):
            result["impact"] = team_actions.impact(db,event,player=player)
            result["teamId"] = db.execute("SELECT team FROM registrations WHERE eventId=? AND playerId=?",
                                         (event["id"], player)).fetchone()[0]
            result["teamCopies"] = db.execute("""SELECT coalesce(sum(json_array_length(a.designs)),0)
                FROM paired_awards a JOIN active_packs p ON p.id=a.personal
                WHERE a.event=? AND a.contributor=? AND a.team IS NOT NULL AND a.dirty=0""",
                (event["id"], player)).fetchone()[0]
        if reason is None:
            return result
        if preview is not None and preview != result:
            raise HTTPException(409,"The impact changed. Select the participant again to review.")
        settle_before_correction(db, event, actor)
        if event.get("dual"):
            team_actions.correct(db,event,actor,"Ban: "+reason,result["impact"])
            db.execute("DELETE FROM league_roles WHERE event=? AND player=?", (event["id"],player))
        now = utc()
        ban = db.execute("""
            INSERT INTO competition_bans(starts,ends,event,playerId,actor,reason,created)
            VALUES(?,?,?,?,?,?,?)
        """, (start,end,event["name"],player,actor,reason,now)).lastrowid
        unwind(db,changes,ban=ban)
        db.executemany("INSERT OR IGNORE INTO award_reversals VALUES(?,?,?,?,?)",
                       [(pid,actor,target["teamId"],now,reason) for pid in packs])
        return dict(result,banId=ban)


def install_competition(app,store,identify,event):
    @app.get("/api/v1/competition/roster")
    def roster(actor: str=Depends(identify),event=Depends(selected_event)):
        with store.connect() as db:
            authorize(db,actor,event)
            if event.get("id"):
                return event_roster(db,event,actor)
            rows = db.execute("""
                SELECT m.id,m.teamId,v.name,
                    coalesce((SELECT max(id) FROM team_moves WHERE playerId=m.id),0) AS version,
                    EXISTS(SELECT 1 FROM competition_admins WHERE playerId=m.id) AS admin,
                    EXISTS(SELECT 1 FROM team_moderators WHERE playerId=m.id AND teamId=m.teamId) AS moderator,
                    b.reason,b.created,b.actor,coalesce(av.name,b.actor) AS actorName FROM players m
                JOIN characters c ON c.playerId=m.id JOIN verified_names v ON v.characterId=c.id
                LEFT JOIN competition_bans b ON b.playerId=m.id AND b.starts=? AND b.ends=?
                LEFT JOIN characters ac ON ac.playerId=b.actor AND ac.id IN (SELECT characterId FROM verified_names)
                LEFT JOIN verified_names av ON av.characterId=ac.id
                WHERE m.id<>? ORDER BY v.name
            """,(event["start"],event["end"],actor))
            teams = db.execute("SELECT t.id,count(p.id) AS size FROM teams t LEFT JOIN players p ON p.teamId=t.id GROUP BY t.id ORDER BY t.id COLLATE NOCASE")
            return dict(event=event,players=list(map(dict,rows)),teams=list(map(dict,teams)))

    @app.get("/api/v1/competition/moves/{player}")
    def move_impact(player: str, actor: str=Depends(identify),event=Depends(selected_event)):
        with store.connect() as db:
            authorize(db,actor,event)
            if not event.get("dual"):
                raise HTTPException(404,"Select a two-pack event")
            return team_actions.impact(db,event,player=player)

    @app.post("/api/v1/competition/moves/{player}")
    def move(player: str, body: Move, actor: str=Depends(identify),event=Depends(selected_event)):
        with store.connect(write=True) as db:
            authorize(db,actor,event)
            if (body.start,body.end)!=(event["start"],event["end"]):
                raise HTTPException(409,"Competition changed. Reload the roster.")
            if event.get("id") and not banned(db,player,event):
                settle_before_correction(db, event, actor)
                if event.get("dual"):
                    effects = team_actions.impact(db,event,player=player)
                    if body.impact is not None and body.impact != effects:
                        raise HTTPException(409,"Team inventory changed. Review the move again.")
                    team_actions.correct(db,event,actor,"Move: "+body.reason,effects)
                result = assign(db,event,actor,player,body)
                # A captain grant belongs to this stint on the old team.
                db.execute("DELETE FROM league_roles WHERE event=? AND player=?", (event["id"], player))
                return result
            if actor==player or banned(db,player,event):
                raise HTTPException(409,"Cannot move yourself or a banned player")
            target = db.execute("""
                SELECT p.teamId,v.name,coalesce((SELECT max(id) FROM team_moves WHERE playerId=p.id),0) AS version
                FROM players p JOIN characters c ON c.playerId=p.id
                JOIN verified_names v ON v.characterId=c.id WHERE p.id=?
            """,(player,)).fetchone()
            if not target:
                raise HTTPException(404,"Verified participant not found")
            if target["teamId"]!=body.fromTeam or target["version"]!=body.version:
                raise HTTPException(409,"Player already moved. Reload the roster.")
            if body.create:
                if len(body.toTeam)>32 or not body.toTeam.isprintable():
                    raise HTTPException(422,"Use a printable team name up to 32 characters")
                if db.execute("SELECT 1 FROM teams WHERE id=? COLLATE NOCASE",(body.toTeam,)).fetchone():
                    raise HTTPException(409,"Team already exists. Reload the roster.")
                db.execute("INSERT INTO teams VALUES(?)",(body.toTeam,))
            if body.toTeam==body.fromTeam or not db.execute("SELECT 1 FROM teams WHERE id=?",(body.toTeam,)).fetchone():
                raise HTTPException(409,"Choose a different existing team")
            db.execute("UPDATE players SET teamId=? WHERE id=?", (body.toTeam,player))
            # A team moderator's grant must never silently follow them or revive on return.
            db.execute("DELETE FROM team_moderators WHERE playerId=?", (player,))
            db.execute("""INSERT INTO team_moderators SELECT playerId,? FROM competition_admins
                          WHERE playerId=?""",(body.toTeam,player))
            move_id = db.execute("""
                INSERT INTO team_moves(starts,ends,playerId,actor,fromTeam,toTeam,reason,created)
                VALUES(?,?,?,?,?,?,?,?)
            """,(body.start,body.end,player,actor,body.fromTeam,body.toTeam,body.reason,utc())).lastrowid
            return dict(name=target["name"],teamId=body.toTeam,version=move_id)

    @app.get("/api/v1/competition/bans/{player}")
    def preview(player: str, actor: str=Depends(identify),event=Depends(selected_event)):
        return review(store,actor,player,event)

    @app.post("/api/v1/competition/bans/{player}")
    def disqualify(player: str, body: Ban, actor: str=Depends(identify),event=Depends(selected_event)):
        return review(store,actor,player,event,body.reason,body.preview)
