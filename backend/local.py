"""Loopback-only development server and synthetic drop adapter."""
import argparse
import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.collection import Collection

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests/fixtures/collection.json").read_text(encoding="utf-8"))


class SyntheticDrop(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: Literal["fixture"]
    sourceId: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    characterId: Literal["character-a", "character-b"]
    itemId: Literal["synthetic-unique"]
    quantity: int = Field(gt=0)
    encounter: Literal["TzKal-Zuk"]
    occurredAt: str
    receivedAt: str


def record_drop(store, data):
    drop = SyntheticDrop.model_validate(data)
    for value in (drop.occurredAt, drop.receivedAt):
        stamp = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        if value != stamp.isoformat() + "Z":
            raise ValueError("Expected a zero-padded UTC timestamp in seconds")
    if drop.receivedAt < drop.occurredAt:
        raise ValueError("Receipt predates drop")
    return store.accept(drop.model_dump(), evidence="synthetic", rule="fixture-zuk-v1")


def seed(store):
    team = FIXTURE["team"]
    design = FIXTURE["design"]
    with store.connect(write=True) as db:
        db.execute("INSERT INTO teams VALUES(?) ON CONFLICT DO NOTHING", (team["id"],))
        for player in team["members"]:
            db.execute("INSERT INTO players VALUES(?,?) ON CONFLICT DO NOTHING",
                       (player, team["id"]))
            db.execute("INSERT INTO characters VALUES(?,?) ON CONFLICT DO NOTHING",
                       (player.replace("player-", "character-"), player))
        db.execute("INSERT INTO designs VALUES(?,?,'standard') ON CONFLICT DO NOTHING",
                   (design["id"], design["setNumber"]))


def make_app(store, tokens):
    app = FastAPI(title="PvM TCG local collection", version="1", docs_url=None,
                  redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def identify(auth: Annotated[HTTPAuthorizationCredentials | None,
                                 Depends(HTTPBearer(auto_error=False))]):
        if not auth or auth.credentials not in tokens:
            raise HTTPException(401, "Unknown local token", headers={"WWW-Authenticate": "Bearer"})
        return tokens[auth.credentials]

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
    def team(player: str = Depends(identify)):
        return store.binder(player, team=True)

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path.home() / ".pvm-tcg/local.sqlite")
    commands = parser.add_subparsers(dest="action", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8001)
    drop = commands.add_parser("drop")
    drop.add_argument("source_id")
    drop.add_argument("--character", choices=["character-a", "character-b"], default="character-a")
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    store = Collection(args.db)
    seed(store)
    if args.action == "drop":
        try:
            pack = record_drop(store, dict(FIXTURE["drop"], sourceId=args.source_id,
                                           characterId=args.character))
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(pack))
    else:
        tokens = {secrets.token_urlsafe(32): p for p in FIXTURE["team"]["members"]}
        for token, player in tokens.items():
            print(f"{player} local token: {token}", flush=True)
        uvicorn.run(make_app(store, tokens), host="127.0.0.1", port=args.port,
                    proxy_headers=False)


if __name__ == "__main__":
    main()
