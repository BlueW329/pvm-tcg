"""Website accounts and manual in-game character verification."""
import hashlib
import re
import secrets
from time import time
from uuid import uuid4

from backend.competition import banned

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")
    password: SecretStr = Field(min_length=1, max_length=256)


class Character(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=32)


def normalize(name):
    name = " ".join(name.replace("_", " ").split())
    if not re.fullmatch(r"[a-zA-Z0-9 -]{1,12}", name):
        raise ValueError("Invalid character name")
    return name


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=67108864)


def verified_character(store, name):
    with store.connect() as db:
        row = db.execute("SELECT characterId FROM verified_names WHERE name=?", (normalize(name),)).fetchone()
        if not row:
            raise ValueError("No verified character")
        return row[0]


def approve(store, username, sender, code, team):
    """Local operator must read sender and code from the same in-game message."""
    with store.connect(write=True) as db:
        claim = db.execute("""
            SELECT * FROM link_requests WHERE username=? AND name=? AND expires>?
        """, (username, normalize(sender), int(time()))).fetchone()
        if not claim or not secrets.compare_digest(claim["digest"], digest(code)):
            raise ValueError("Invalid or expired link request")
        if not db.execute("SELECT 1 FROM teams WHERE id=?", (team,)).fetchone():
            raise ValueError("Unknown team")
        player, character = uuid4().hex, uuid4().hex
        db.execute("INSERT INTO players VALUES(?,?)", (player, team))
        db.execute("INSERT INTO characters VALUES(?,?)", (character, player))
        db.execute("INSERT INTO verified_names VALUES(?,?,?)", (claim["name"], character, int(time())))
        db.execute("UPDATE accounts SET playerId=? WHERE username=?", (player, claim["username"]))
        db.execute("DELETE FROM link_requests WHERE name=?", (claim["name"],))


def install_accounts(app, store, fixture_tokens, discord=None, event=None):
    router = APIRouter(prefix="/api/v1")

    def limit(request: Request):
        now = int(time())
        address = request.client.host
        with store.connect(write=True) as db:
            db.execute("DELETE FROM auth_attempts WHERE attemptedAt<=?", (now - 60,))
            if db.execute("SELECT COUNT(*) FROM auth_attempts WHERE address=?", (address,)).fetchone()[0] >= 10:
                raise HTTPException(429, "Try again in a minute")
            db.execute("INSERT INTO auth_attempts VALUES(?,?)", (address, now))

    cookie_path = "/api/v1"
    secure = bool(discord and discord.redirect.startswith("https://"))
    cookie_name = "pvm_remember"

    def issue(db, username, response, remember=False, previous=None):
        token = secrets.token_urlsafe(32)
        now = int(time())
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        lifetime = 14 * 86400 if remember else 86400
        if previous:
            db.execute("DELETE FROM sessions WHERE digest=?", (digest(previous),))
            response.delete_cookie(cookie_name,path=cookie_path,secure=secure,httponly=True,samesite="strict")
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), username, now + lifetime))
        response.headers["Cache-Control"] = "no-store"
        if remember:
            response.set_cookie(cookie_name,token,max_age=lifetime,path=cookie_path,
                                secure=secure,httponly=True,samesite="strict")
            return {"remembered":True,"expiresIn":lifetime}
        return {"token": token, "expiresIn": lifetime}

    @router.post("/register", status_code=201, dependencies=[Depends(limit)])
    def register(body: Credentials, response: Response):
        password = body.password.get_secret_value()
        if len(password) < 15:
            raise HTTPException(422, "Use at least 15 characters for your PvM TCG password")
        salt = secrets.token_bytes(16)
        hashed = password_hash(password, salt)
        with store.connect(write=True) as db:
            result = db.execute("""
                INSERT INTO accounts(username,salt,scryptV1) VALUES(?,?,?)
                ON CONFLICT(username) DO NOTHING
            """, (body.username, salt, hashed))
            if not result.rowcount:
                raise HTTPException(409, "Username unavailable")
            return issue(db, body.username, response)

    @router.post("/login", dependencies=[Depends(limit)])
    def login(body: Credentials, response: Response):
        with store.connect() as db:
            row = db.execute("SELECT * FROM accounts WHERE username=? AND NOT EXISTS (SELECT 1 FROM discord_identities i WHERE i.username=accounts.username AND i.discord_only=1)", (body.username,)).fetchone()
        hashed = password_hash(body.password.get_secret_value(), row["salt"] if row else bytes(16))
        if not row or not secrets.compare_digest(hashed, row["scryptV1"]):
            raise HTTPException(401, "Invalid username or password")
        with store.connect(write=True) as db:
            return issue(db, row["username"], response)

    def bearer(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
        if auth:
            return auth.credentials
        # Cookie authentication requires our same-origin API client, including reads.
        if discord and request.headers.get("X-PvM-Login")=="discord" and "authorization" not in request.headers:
            origin = str(request.base_url).rstrip("/")
            if (request.headers.get("origin",origin)==origin and
                    request.headers.get("sec-fetch-site","same-origin")=="same-origin" and
                    discord.redirect == origin + "/api/v1/discord/callback"):
                value = request.cookies.get(cookie_name)
                if value and value not in fixture_tokens:
                    return value
        raise HTTPException(401, "Sign in required")

    def account(token: str = Depends(bearer)):
        with store.connect() as db:
            row = db.execute("""
                SELECT a.username,a.playerId,v.name AS character
                FROM sessions s JOIN accounts a ON a.username=s.username
                LEFT JOIN characters c ON c.playerId=a.playerId
                LEFT JOIN verified_names v ON v.characterId=c.id
                WHERE s.digest=? AND s.expires>?
            """, (digest(token), int(time()))).fetchone()
        if not row:
            raise HTTPException(401, "Sign in required")
        return dict(row)

    @router.get("/me")
    def me(user=Depends(account)):
        with store.connect() as db:
            moderator = db.execute("""
                SELECT 1 FROM team_moderators t JOIN players p
                ON p.id=t.playerId AND p.teamId=t.teamId WHERE p.id=?
            """, (user["playerId"],)).fetchone()
            linked = db.execute("SELECT 1 FROM discord_identities WHERE username=?", (user["username"],)).fetchone()
            restricted = banned(db,user["playerId"],event)
            admin = db.execute("SELECT 1 FROM competition_admins WHERE playerId=?", (user["playerId"],)).fetchone()
            credits = 0
            if event and not restricted:
                credits = db.execute("""
                    SELECT count(*) FROM trade_credits t JOIN trade_swaps s ON t.tradeId=s.id
                    WHERE t.playerId=? AND s.starts=? AND s.ends=?
                """,(user["playerId"],event["start"],event["end"])).fetchone()[0]
        return dict(user, discordLinked=bool(linked), competitionBanned=restricted, tradeCredits=credits,
                    competitionAdmin=bool(admin and event and not restricted),
                    role="moderator" if moderator and not restricted else "member")

    @router.post("/logout", status_code=204)
    def logout(request: Request, response: Response, token: str = Depends(bearer)):
        with store.connect(write=True) as db:
            db.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))
            if request.cookies.get(cookie_name)==token:
                response.delete_cookie(cookie_name,path=cookie_path,secure=secure,httponly=True,samesite="strict")

    @router.post("/character")
    def link(body: Character, response: Response, user=Depends(account)):
        try:
            name = normalize(body.name)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        code = secrets.token_hex(5)
        with store.connect(write=True) as db:
            linked = db.execute("SELECT playerId FROM accounts WHERE username=?", (user["username"],)).fetchone()[0]
            if linked or db.execute("SELECT 1 FROM verified_names WHERE name=?", (name,)).fetchone():
                raise HTTPException(409, "Account or character already linked")
            db.execute("DELETE FROM link_requests WHERE expires<=? OR username=?", (int(time()), user["username"]))
            db.execute("INSERT INTO link_requests VALUES(?,?,?,?)",
                       (user["username"], name, digest(code), int(time()) + 900))
        response.headers["Cache-Control"] = "no-store"
        return {"name": name, "code": code, "expiresIn": 900}

    def identify(token: str = Depends(bearer)):
        if token in fixture_tokens:
            return fixture_tokens[token]
        player = account(token)["playerId"]
        if not player:
            raise HTTPException(403, "Verify your character first")
        return player

    if discord:
        from backend.discord_login import install_discord
        install_discord(router, store, discord, limit, bearer, issue, cookie_name)
    app.include_router(router)
    return identify
