"""Website competitions, private registrations and event-local teams."""
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend import collector


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def organizer(db, actor):
    if not db.execute("SELECT 1 FROM competition_admins WHERE playerId=?", (actor,)).fetchone():
        raise HTTPException(403,"Competition admin required")


def lookup(db, key):
    row = db.execute("SELECT id,name,start,end,closes FROM events WHERE id=?", (key,)).fetchone()
    if not row:
        raise HTTPException(404,"Unknown competition")
    result = dict(row)
    if db.execute("SELECT 1 FROM paired_events WHERE event=?", (key,)).fetchone():
        result["dual"] = True
        if collector.enabled(db, key):
            result["collector"] = True
            result["jokersReleased"] = collector.jokers_released(db, key)
    return result


def selected_event(request: Request):
    key = request.headers.get("X-PvM-Event")
    with request.app.state.store.connect() as db:
        if not key:
            # Omitting the header must not expose a previous shared roster.
            row=db.execute("""SELECT id FROM events ORDER BY end<=:now,
                              CASE WHEN end>:now THEN start END ASC,start DESC LIMIT 1""",{"now":now()}).fetchone()
            if not row:
                return request.app.state.legacy_event
            key=row[0]
        return lookup(db,key)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Competition(Input):
    dual: bool = False
    dailyTokens: int = Field(default=3, ge=1, le=15)
    tokenCap: int = Field(default=12, ge=1, le=100)
    refundHours: int = Field(default=72, ge=1, le=720)
    name: str = Field(min_length=1,max_length=80)
    start: str
    end: str
    closes: str
    questions: list[str] = Field(default_factory=list,max_length=30)


class Adjustment(Input):
    effective: str
    reason: str = Field(min_length=1, max_length=500)


class ReleaseReason(Input):
    reason: str = Field(min_length=1, max_length=500)


class Submission(Input):
    answers: dict[str,str] = Field(max_length=30)


def questions(db,key):
    return json.loads(db.execute("SELECT questions FROM events WHERE id=?", (key,)).fetchone()[0])


def mirror_submissions(store,directory,key):
    """Export answers only. The SQLite rows remain authoritative after an I/O failure."""
    # Re-read after commit, serialized with other submissions to avoid stale replacement.
    with store.connect(write=True) as db:
        event=lookup(db,key)
        rows=db.execute("""SELECT r.playerId,v.name,r.submitted,r.answers FROM registrations r
            JOIN characters c ON c.playerId=r.playerId JOIN verified_names v ON v.characterId=c.id
            WHERE r.eventId=? ORDER BY r.playerId""",(key,))
        payload=dict(schema=1,event=event,questions=questions(db,key),
                     registrations=[dict(r,answers=json.loads(r["answers"])) for r in rows])
        target=directory/f"submissions-{event['id']}.json"
        with NamedTemporaryFile(dir=directory,mode="w",encoding="utf-8",delete=False) as tmp:
            try:
                json.dump(payload,tmp,indent=2,ensure_ascii=False)
                tmp.close()
                os.replace(tmp.name,target)
            finally:
                Path(tmp.name).unlink(missing_ok=True)


def install_events(app,store,identify,legacy,directory=None):
    if directory is not None:
        directory=Path(directory).expanduser().resolve()
        if directory.is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Choose a private registration directory outside the checkout")
        directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    app.state.store,app.state.legacy_event = store,legacy

    @app.get("/api/v1/events")
    def listing(player: str=Depends(identify)):
        with store.connect() as db:
            rows = db.execute("""
                SELECT e.id,e.name,e.start,e.end,e.closes,r.submitted,r.team,
                       b.id IS NOT NULL AS banned,pe.rules AS pairedRules
                FROM events e LEFT JOIN registrations r ON r.eventId=e.id AND r.playerId=?
                LEFT JOIN competition_bans b ON b.starts=e.start AND b.ends=e.end AND b.playerId=?
                LEFT JOIN paired_events pe ON pe.event=e.id
                ORDER BY e.start DESC
            """,(player,player))
            stamp = now()
            items = list(map(dict, rows))
            for item in items:
                config = item.pop("pairedRules")
                if not config:
                    continue
                item["dual"] = True
                if collector.enabled(db, item["id"]):
                    item["collector"] = True
                    item["jokersReleased"] = collector.jokers_released(db, item["id"])
                if item["start"] <= stamp < item["end"]:
                    from backend.economy import spotlight
                    rules = json.loads(config)
                    if rules.get("rotation"):
                        day = (datetime.fromisoformat(stamp) - datetime.fromisoformat(item["start"])).days
                        item["spotlight"] = [db.execute("SELECT name FROM encounters WHERE encounter_id=?",
                            (boss,)).fetchone()[0] for boss in spotlight(rules, day)]
            return dict(now=stamp,events=items)

    @app.post("/api/v1/events",status_code=201)
    def create(body: Competition, actor: str=Depends(identify)):
        with store.connect(write=True) as db:
            organizer(db,actor)
            for stamp in (body.closes,body.start,body.end):
                try:
                    fmt="%Y-%m-%dT%H:%M:%SZ"
                    if datetime.strptime(stamp,fmt).strftime(fmt)!=stamp:
                        raise ValueError()
                except ValueError:
                    raise HTTPException(422,"Use UTC dates with seconds") from None
            if not now()<body.closes<=body.start<body.end:
                raise HTTPException(422,"Close registration in the future, at or before the event starts. End after the start.")
            if any(not q or len(q)>180 for q in body.questions) or len(set(body.questions))!=len(body.questions):
                raise HTTPException(422,"Use distinct questions of 1–180 characters")
            if (legacy and legacy["start"]<body.end and body.start<legacy["end"]) or db.execute(
                    "SELECT 1 FROM events WHERE start<? AND end>?",(body.end,body.start)).fetchone():
                raise HTTPException(409,"These dates overlap another competition")
            key=uuid4().hex
            fields=[dict(id=f"q{i}",label=q) for i,q in enumerate(body.questions,1)]
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                       (key,body.name,body.closes,body.start,body.end,json.dumps(fields),actor,now()))
            if body.dual:
                if body.dailyTokens > body.tokenCap:
                    raise HTTPException(422, "Daily tokens cannot exceed the cap")
                from backend.discovery import initial
                try:
                    settings = initial()
                except (OSError, ValueError):
                    raise HTTPException(503, "Reward configuration unavailable") from None
                db.execute("INSERT INTO paired_events VALUES(?,?)", (key, json.dumps(settings)))
                db.execute("""UPDATE leagues SET rules=json_set(rules,
                    '$.tokens',?,'$.cap',?,'$.refundHours',?) WHERE event=?""",
                    (body.dailyTokens,body.tokenCap,body.refundHours,key))
            return lookup(db,key)

    @app.post("/api/v1/events/{key}/reward-revisions", status_code=201)
    def adjust(key: str, body: Adjustment, actor: str=Depends(identify)):
        from backend import discovery
        with store.connect(write=True) as db:
            organizer(db, actor)
            if not os.environ.get("PVM_DISCOVERY_RULES"):
                raise HTTPException(409, "Configure a private reward file first")
            try:
                settings = discovery.initial()
            except (OSError, ValueError):
                raise HTTPException(503, "Reward configuration unavailable") from None
            try:
                revision = discovery.schedule(db, key, settings, body.effective, actor, body.reason, now())
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            return dict(revision=revision, effective=body.effective)

    @app.post("/api/v1/events/{key}/release-jokers")
    def release_jokers(key: str, body: ReleaseReason, actor: str = Depends(identify)):
        with store.connect(write=True) as db:
            organizer(db, actor)
            event = lookup(db, key)
            if db.execute("SELECT 1 FROM competition_bans WHERE playerId=? AND starts=? AND ends=?",
                          (actor, event["start"], event["end"])).fetchone():
                raise HTTPException(403, "Competition access revoked")
            try:
                return collector.release_jokers(db, key, actor, body.reason, now())
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None

    @app.get("/api/v1/events/{key}/form")
    def form(key: str, player: str=Depends(identify)):
        with store.connect() as db:
            event=lookup(db,key)
            row=db.execute("SELECT answers FROM registrations WHERE eventId=? AND playerId=?",(key,player)).fetchone()
            return dict(event=event,questions=questions(db,key),answers=json.loads(row[0]) if row else {})

    @app.post("/api/v1/events/{key}/register")
    def register(key: str, body: Submission, player: str=Depends(identify)):
        with store.connect(write=True) as db:
            event=lookup(db,key)
            stamp=now()
            if stamp>=event["closes"]:
                raise HTTPException(409,"Registration has closed")
            if db.execute("SELECT 1 FROM competition_bans WHERE playerId=? AND starts=? AND ends=?",
                          (player,event["start"],event["end"])).fetchone():
                raise HTTPException(403,"Competition access revoked")
            if body.answers.keys()!={q["id"] for q in questions(db,key)} or any(
                    not v or len(v)>500 for v in body.answers.values()):
                raise HTTPException(422,"Answer each question in 1–500 characters")
            db.execute("""INSERT INTO registrations(eventId,playerId,answers,submitted) VALUES(?,?,?,?)
                          ON CONFLICT(eventId,playerId) DO UPDATE SET answers=excluded.answers,submitted=excluded.submitted""",
                       (key,player,json.dumps(body.answers),stamp))
        if directory:
            try:
                mirror_submissions(store,directory,key)
            except OSError:
                logging.exception("Registration saved but private export failed for event %s",key)
        return dict(registered=True,submitted=stamp)

    @app.get("/api/v1/events/{key}/registrations.json")
    def download(key: str, actor: str=Depends(identify)):
        with store.connect() as db:
            organizer(db,actor)
            event=lookup(db,key)
            if db.execute("SELECT 1 FROM competition_bans WHERE playerId=? AND starts=? AND ends=?",
                          (actor,event["start"],event["end"])).fetchone():
                raise HTTPException(403,"Competition access revoked")
            rows=db.execute("""
                SELECT r.playerId,v.name,r.team,r.submitted,r.answers,b.id IS NOT NULL AS banned
                FROM registrations r JOIN characters c ON c.playerId=r.playerId
                JOIN verified_names v ON v.characterId=c.id JOIN events e ON e.id=r.eventId
                LEFT JOIN competition_bans b ON b.playerId=r.playerId AND b.starts=e.start AND b.ends=e.end
                WHERE r.eventId=? ORDER BY r.playerId
            """,(key,))
            payload=dict(schema=1,event=event,questions=questions(db,key),exported=now(),
                         registrations=[dict(r,answers=json.loads(r["answers"]),banned=bool(r["banned"])) for r in rows])
            return JSONResponse(payload,headers={"Cache-Control":"no-store",
                "Content-Disposition":f'attachment; filename="registrations-{event["id"]}.json"'})


def roster(db,event,actor):
    rows=db.execute("""
        SELECT r.playerId AS id,r.team AS teamId,r.version,r.answers,v.name,b.reason,b.created,b.actor,
               coalesce(av.name,b.actor) AS actorName, a.playerId IS NOT NULL AS admin
        FROM registrations r JOIN characters c ON c.playerId=r.playerId JOIN verified_names v ON v.characterId=c.id
        LEFT JOIN competition_admins a ON a.playerId=r.playerId
        LEFT JOIN competition_bans b ON b.playerId=r.playerId AND b.starts=? AND b.ends=?
        LEFT JOIN characters ac ON ac.playerId=b.actor LEFT JOIN verified_names av ON av.characterId=ac.id
        WHERE r.eventId=? ORDER BY v.name
    """,(event["start"],event["end"],event["id"]))
    teams=db.execute("""SELECT t.name AS id,count(r.playerId) AS size FROM event_teams t
        LEFT JOIN registrations r ON t.eventId=r.eventId AND t.name=r.team
        WHERE t.eventId=? GROUP BY t.name ORDER BY t.name""",(event["id"],))
    players = list(map(dict,rows))
    fields = questions(db,event["id"])
    for player in players:
        answers = json.loads(player.pop("answers"))
        player["responses"] = [dict(question=q["label"],answer=answers[q["id"]]) for q in fields]
    return dict(event=event,players=players,teams=list(map(dict,teams)),actor=actor)


def assign(db,event,actor,player,body):
    key=event["id"]
    row=db.execute("""SELECT r.team,r.version,v.name FROM registrations r
        JOIN characters c ON c.playerId=r.playerId JOIN verified_names v ON v.characterId=c.id
        WHERE r.eventId=? AND r.playerId=?""",(key,player)).fetchone()
    if not row or row["team"]!=body.fromTeam or row["version"]!=body.version:
        raise HTTPException(409,"Registration changed. Reload the roster.")
    if now()>=event["end"]:
        raise HTTPException(409,"This competition has ended")
    if body.create:
        if len(body.toTeam)>32 or not body.toTeam.isprintable():
            raise HTTPException(422,"Use a printable team name up to 32 characters")
        if not db.execute("INSERT OR IGNORE INTO event_teams VALUES(?,?)",(key,body.toTeam)).rowcount:
            raise HTTPException(409,"Team already exists")
    team=db.execute("SELECT name FROM event_teams WHERE eventId=? AND name=?",(key,body.toTeam)).fetchone()
    if not team or team[0]==row["team"]:
        raise HTTPException(409,"Choose a different event team")
    db.execute("UPDATE registrations SET team=?,version=version+1 WHERE eventId=? AND playerId=?",
               (team[0],key,player))
    db.execute("""INSERT INTO event_moves(eventId,playerId,actor,fromTeam,toTeam,reason,created)
                  VALUES(?,?,?,?,?,?,?)""",(key,player,actor,row["team"],team[0],body.reason,now()))
    return dict(name=row["name"],teamId=team[0],version=row["version"]+1)
