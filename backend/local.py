"""Loopback-only development server and synthetic drop adapter."""
import argparse
import mimetypes
import sqlite3
import json
from getpass import getpass
import secrets
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response, JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from backend.standings import event_window, standings
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import catalogue as library, collector, finishes
from backend.accounts import approve, install_accounts, verified_character
from backend.collection import Collection
from backend.events import selected_event, install_events
from backend.competition import install_competition
from backend.audit import install_audit
from backend.discord_login import Discord
from backend.health import health
from backend.recovery import snapshot, verify as verify_database
from backend.moderation import install_moderation, set_role
from backend.synthetic import award, validate_drop
from backend.tracker import Tracker, install_tracker

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests/fixtures/collection.json").read_text(encoding="utf-8"))


def record_drop(store, data, *, event=None):
    drop = validate_drop(data)
    if not drop["characterId"].startswith("character-"):
        with store.connect() as db:
            if not db.execute("SELECT 1 FROM verified_names WHERE characterId=?", (drop["characterId"],)).fetchone():
                raise ValueError("Unverified character")
    return award(store, drop, event=event)


def seed(store):
    team = FIXTURE["team"]
    with store.connect(write=True) as db:
        db.execute("INSERT INTO teams VALUES(?) ON CONFLICT DO NOTHING", (team["id"],))
        for player in team["members"]:
            db.execute("INSERT INTO players VALUES(?,?) ON CONFLICT DO NOTHING",
                       (player, team["id"]))
            db.execute("INSERT INTO characters VALUES(?,?) ON CONFLICT DO NOTHING",
                       (player.replace("player-", "character-"), player))


def make_app(store, tokens, event=None, *, tracker=None, test_packs=False, discord=None, registration_dir=None,
             pilot_ids=None,public_host=None):
    if pilot_ids is not None and (not pilot_ids or not discord or not public_host or tokens or test_packs or tracker or event):
        raise ValueError("Pilot requires invited accounts, Discord and a public host, without local fixtures")
    app = FastAPI(lifespan=tracker.lifespan if tracker else None, title="PvM TCG local collection", version="1", docs_url=None,
                  redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[public_host] if pilot_ids is not None else ["127.0.0.1", "localhost"])

    @app.exception_handler(RequestValidationError)
    async def invalid_body(request, exc):
        # FastAPI defaults can echo raw credentials in validation errors.
        return JSONResponse(status_code=422, content={"detail": "Invalid request fields"})

    identify = install_accounts(app, store, tokens, discord, event, pilot_ids)
    install_events(app,store,identify,event,registration_dir)
    # Manual review shares the authenticated player identity in both server
    # modes. It remains available independently of the test dispenser.
    from backend.claims import install_claims
    install_claims(app,store,identify)
    from backend.league import install_league
    install_league(app, store, identify)
    install_moderation(app, store, identify, event)
    install_competition(app,store,identify,event)
    install_audit(app,store,identify,event)
    if pilot_ids is not None:
        from backend.pack_tester import install_pilot_packs
        install_pilot_packs(app,store,identify)
    if test_packs:
        from backend.pack_tester import install_pack_tester
        install_pack_tester(app, store, identify, event)
    if tracker:
        install_tracker(app, tracker, identify)

    @app.get("/api/v1/packs")
    def packs(player: str = Depends(identify)):
        return store.pending(player)

    @app.post("/api/v1/packs/{pack_id}/open")
    async def open_pack(pack_id: str, request: Request, player: str = Depends(identify)):
        if await request.body():
            raise HTTPException(422, "Opening a pack takes no request body")
        try:
            return await run_in_threadpool(store.open_pack, player, pack_id)
        except LookupError:
            raise HTTPException(404, "Pack not found") from None

    @app.get("/api/v1/binder")
    def personal(player: str = Depends(identify)):
        return store.binder(player)

    @app.get("/api/v1/team/binder")
    def team(spoilers: bool = False, player: str = Depends(identify), event=Depends(selected_event)):
        return store.binder(player, team=True, event=event, spoilers=spoilers)

    @app.get("/api/v1/hiscores")
    def hiscores(background: bool = False, player: str = Depends(identify), event=Depends(selected_event)):
        return standings(store, player, event, track_viewer=not background, include_viewers=True)

    @app.get("/")
    def website():
        html = (ROOT / "participant/index.html").read_text(encoding="utf-8")
        mode = 'data-mode="server"' + (' data-tracker="fixture"' if tracker else '')
        if discord:
            mode += ' data-discord="enabled"'
        if pilot_ids is not None:
            mode += ' data-pilot="enabled"'
        if test_packs:
            mode += ' data-test-packs="enabled"'
        return HTMLResponse(html.replace('data-mode="demo"', mode))

    @app.get("/data/base-set.json")
    def catalogue():
        data = json.loads(library.BASE.read_text(encoding="utf-8"))
        data["finishes"] = finishes.catalogue_metadata()
        with store.connect() as db:
            hidden = collector.hidden_art(db)
            for row in db.execute("""SELECT d.design_id, d.flavour, d.kind, a.asset
                                     FROM card_designs d JOIN design_assets a USING(design_id)"""):
                if row["design_id"] in hidden:
                    continue
                meta = json.loads(row["asset"])
                entry = dict(installed=True, flavour=row["flavour"] or "")
                rev = ((meta.get("faces") or {}).get("front") or {}).get("sha256", "")[:12]
                if rev:
                    entry["assetRev"] = rev
                data["designs"][row["design_id"]].update(entry)
        return data

    @app.get("/data/designs/{design_id}/{face}")
    def image(design_id: str, face: Literal["thumb", "front", "back"], request: Request, v: str = ""):
        with store.connect() as db:
            if collector.is_joker(design_id) and design_id in collector.hidden_art(db):
                raise HTTPException(404, "Missing design")
            row = db.execute("SELECT asset FROM design_assets WHERE design_id=?", (design_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Missing design")
        try:
            raw, media, digest = library.read_face(store.path, row[0], face)
        except LookupError:
            raise HTTPException(404, "Missing design") from None
        etag = f'"{digest}"'
        cache = ("public, max-age=31536000, immutable"
                 if v and len(v) >= 8 and digest.startswith(v)
                 else "public, max-age=3600")
        headers = {"ETag": etag, "Cache-Control": cache}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(raw, media_type=media, headers=headers)

    if pilot_ids is not None:
        @app.get("/participant/index.html")
        def no_preview():
            raise HTTPException(404,"Preview disabled")
    mimetypes.add_type("text/javascript", ".js")
    for directory in (("renderer",) if pilot_ids is not None else ("studio", "renderer", "assets/frames", "website")):
        app.mount("/" + directory, StaticFiles(directory=ROOT / directory, html=True))

    app.mount("/participant", StaticFiles(directory=ROOT / "participant"))
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path.home() / ".pvm-tcg/local.sqlite")
    commands = parser.add_subparsers(dest="action", required=True)
    monitor = commands.add_parser("health", help="Report tracker gaps, overdue checks and pending packs")
    monitor.add_argument("--fixture-feed", type=Path, help="Compare tracked accounts to this test feed")
    backup = commands.add_parser("backup", help="Snapshot --db to a new private SQLite file")
    backup.add_argument("destination", type=Path)
    restore = commands.add_parser("restore", help="Restore a snapshot into a new database")
    restore.add_argument("source", type=Path)
    restore.add_argument("destination", type=Path)
    commands.add_parser("verify-db", help="Check --db without seeding or migrating it")
    example = commands.add_parser("fixture-example")
    example.add_argument("--rsn", required=True)
    example.add_argument("path", type=Path)
    serve = commands.add_parser("serve")
    serve.add_argument("--demo-tokens", action="store_true", help="Enable synthetic player access")
    serve.add_argument("--fixture-feed", type=Path, help="Local synthetic feed JSON for manual and scheduled checks")
    serve.add_argument("--test-packs", action="store_true",
                       help="Allow linked players to issue real test packs that count in collections")
    serve.add_argument("--registration-dir",type=Path,help="Private directory for automatic JSON submissions")
    serve.add_argument("--event")
    serve.add_argument("--start")
    serve.add_argument("--end")
    serve.add_argument("--port", type=int, default=8001)
    drop = commands.add_parser("drop")
    drop.add_argument("source_id")
    drop.add_argument("--item", default="synthetic-unique")
    drop.add_argument("--event")
    mapping = commands.add_parser("map-item")
    mapping.add_argument("item")
    mapping.add_argument("number", type=int)
    mapping.add_argument("material")
    install = commands.add_parser("install-design")
    install.add_argument("path", type=Path)
    target = drop.add_mutually_exclusive_group()
    target.add_argument("--character", choices=["character-a", "character-b"], default="character-a")
    target.add_argument("--rsn")
    create_team = commands.add_parser("create-team")
    create_team.add_argument("name")
    role = commands.add_parser("set-role")
    role.add_argument("name")
    role.add_argument("role", choices=["member", "moderator", "admin"])
    verify = commands.add_parser("verify")
    verify.add_argument("username")
    verify.add_argument("sender")
    verify.add_argument("--team", help="Legacy collection group only")
    args = parser.parse_args()
    if args.action == "health":
        try:
            report = health(args.db, args.fixture_feed)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            print(json.dumps({"status":"error","detail":"Check the database path, schema and sync reports"}))
            raise SystemExit(2) from None
        print(json.dumps(report, sort_keys=True))
        raise SystemExit(1 if report["status"] == "attention" else 0)
    if args.action in ("backup", "restore", "verify-db"):
        try:
            if args.action == "verify-db":
                report = verify_database(args.db)
            else:
                source = args.source if args.action == "restore" else args.db
                report = snapshot(source, args.destination)
        except (OSError, sqlite3.Error, ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(report, sort_keys=True))
        return
    args.db.parent.mkdir(parents=True, exist_ok=True)
    store = Collection(args.db)
    seed(store)
    if args.action in ("map-item", "install-design"):
        try:
            print(library.install(store, args.path) if args.action == "install-design"
                  else library.map_item(store, args.item, args.number, args.material))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    elif args.action == "fixture-example":
        try:
            cid = verified_character(store, args.rsn)
            records = [dict(FIXTURE["drop"], seq=n, characterId=cid, sourceId=f"sample-{cid}-{n}")
                       for n in (1, 2)]
            with args.path.open("x", encoding="utf-8") as output:
                json.dump({cid: dict(through=2, records=records)}, output, indent=2)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    elif args.action == "create-team":
        name = args.name.strip()
        if not 1 <= len(name) <= 48:
            parser.error("Use a team name of 1–48 characters")
        with store.connect(write=True) as db:
            db.execute("INSERT INTO teams VALUES(?) ON CONFLICT DO NOTHING", (name,))
    elif args.action == "set-role":
        try:
            set_role(store, args.name, args.role)
        except ValueError as exc:
            parser.error(str(exc))
        print("Team role updated")
    elif args.action == "verify":
        try:
            approve(store, args.username, args.sender, getpass("In-game code: ").strip(), args.team)
        except ValueError as exc:
            parser.error(str(exc))
        print("Character linked")
    elif args.action == "drop":
        try:
            character = verified_character(store, args.rsn) if args.rsn is not None else args.character
            pack = record_drop(store, dict(FIXTURE["drop"], sourceId=args.source_id,
                                           characterId=character, itemId=args.item), event=args.event)
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(pack))
    else:
        tokens = {}
        if args.demo_tokens:
            tokens = {secrets.token_urlsafe(32): p for p in FIXTURE["team"]["members"]}
        for token, player in tokens.items():
            print(f"{player} local token: {token}", flush=True)
        try:
            discord = Discord.configured()
            event = event_window(args.event, args.start, args.end)
        except ValueError as exc:
            parser.error(str(exc))
        tracker = Tracker(store, args.fixture_feed, event) if args.fixture_feed else None
        uvicorn.run(make_app(store, tokens, event, tracker=tracker, test_packs=args.test_packs, discord=discord,registration_dir=args.registration_dir), host="127.0.0.1", port=args.port,
                    proxy_headers=False, access_log=not bool(discord))


if __name__ == "__main__":
    main()
