"""Private, invite-only rehearsal. Kept separate from the local fixture server."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
import os
from pathlib import Path
import re
import sqlite3
import shutil
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
import uvicorn

from backend import paired
from backend.accounts import approve
from backend.collection import Collection
from backend.discord_login import Discord
from backend.local import make_app
from backend.moderation import set_role
from backend.recovery import snapshot, verify


def configured_app(directory):
    discord = Discord.configured()
    if not discord or not discord.redirect.startswith("https://"):
        raise ValueError("Set the three Discord settings with an HTTPS callback")
    host = urlsplit(discord.redirect).hostname
    if not host or discord.redirect != f"https://{host}/api/v1/discord/callback":
        raise ValueError("Use the exact HTTPS callback with the public hostname")
    ids = frozenset(s.strip() for s in os.getenv("PVM_PILOT_IDS","").split(","))
    if not all(re.fullmatch(r"[1-9][0-9]{0,19}", uid) for uid in ids):
        raise ValueError("PVM_PILOT_IDS must list invited Discord user IDs, separated by commas")
    directory = Path(directory).resolve()
    if directory.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep pilot data outside the repository")
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    store = Collection(directory/"pilot.sqlite")
    app = make_app(store,{},discord=discord,registration_dir=directory/"registrations",
                   pilot_ids=ids,public_host=host)

    @app.get("/healthz")
    def readiness():
        try:
            with store.connect() as db:
                if db.execute("SELECT 1 FROM paired_events LIMIT 1").fetchone():
                    paired.attach(db,store.path)
                    db.execute("SELECT 1 FROM teamdb.receipts t JOIN teamdb.copies c ON c.pack=t.id LIMIT 1")
                    db.execute("SELECT 1 FROM teamdb.positions LIMIT 1")
                if (db.execute("SELECT COUNT(*) FROM card_designs").fetchone()[0]==280
                        and not db.execute("SELECT 1 FROM paired_awards WHERE dirty=1 UNION ALL SELECT 1 FROM pending_positions LIMIT 1").fetchone()):
                    return {"ready":True}
        except (sqlite3.Error, ValueError):
            pass
        return JSONResponse({"ready":False},status_code=503)

    @app.middleware("http")
    async def transport(request,call_next):
        if request.url.scheme!="https":
            return JSONResponse({"detail":"HTTPS required"},status_code=400)
        response=await call_next(request)
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Content-Type-Options"]="nosniff"
        # The drop dialog uses blob URLs for local and authenticated previews.
        # Allow them for images only, keeping scripts restricted to this origin.
        response.headers["Content-Security-Policy"]=(
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
        if request.url.path.startswith("/api/") or request.url.path=="/":
            response.headers["Cache-Control"]="no-store"
        return response

    return app


def backup(directory):
    target=directory/"backups"
    target.mkdir(mode=0o700,exist_ok=True)
    name=datetime.now(timezone.utc).strftime("pilot-%Y%m%d-%H%M%S-%f.sqlite")
    snapshot(directory/"pilot.sqlite",target/name)
    # Prune only this job's own files, after the new backup passes verification.
    backups=sorted(p for p in target.iterdir() if re.fullmatch(r"pilot-\d{8}-\d{6}-\d{6}\.sqlite",p.name))
    for old in backups[:-14]:
        old.unlink()
        Path(str(old)+".teams").unlink(missing_ok=True)
        assets = Path(str(old)+".assets")
        if assets.is_dir() and not assets.is_symlink():
            shutil.rmtree(assets)
    return target/name


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=Path("/var/lib/pvm-tcg"))
    commands=parser.add_subparsers(dest="action",required=True)
    for name in ("serve","backup","check"):
        commands.add_parser(name)
    link=commands.add_parser("verify")
    link.add_argument("username")
    link.add_argument("character")
    role=commands.add_parser("role")
    role.add_argument("character")
    role.add_argument("role",choices=["admin","member"])
    args=parser.parse_args()
    path=args.data/"pilot.sqlite"
    if args.action=="serve":
        uvicorn.run(configured_app(args.data),host="127.0.0.1",port=8001,
                    access_log=False,proxy_headers=True,forwarded_allow_ips="127.0.0.1")
        return
    if not path.is_file():
        parser.error("Start the pilot once before managing it")
    if args.action=="backup":
        print(backup(args.data))
    elif args.action=="check":
        print(verify(path))
    elif args.action=="verify":
        approve(Collection(path),args.username,args.character,getpass("Private in-game code: ").strip(),None)
        print("Verified")
    else:
        set_role(Collection(path),args.character,args.role)
        print("Role updated")


if __name__=="__main__":
    main()
