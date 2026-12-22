"""Discord authorization-code login. Provider tokens never enter the browser or SQLite."""
import os
import re
import secrets
from dataclasses import dataclass, field
from time import time
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from backend.accounts import digest

API = "https://discord.com/api/v10"
PATH = "/api/v1/discord"
HEADERS = {"Cache-Control":"no-store", "Referrer-Policy":"no-referrer"}


@dataclass(frozen=True)
class Discord:
    client_id: str
    secret: str = field(repr=False)
    redirect: str

    @classmethod
    def configured(cls):
        values = [os.getenv("PVM_DISCORD_"+name, "").strip() for name in ("CLIENT_ID","CLIENT_SECRET","REDIRECT_URI")]
        if not any(values):
            return None
        if not all(values) or not values[0].isdigit():
            raise ValueError("Set all three PVM_DISCORD settings")
        url = urlsplit(values[2])
        if (url.path != PATH+"/callback" or url.query or url.fragment or url.username or not url.hostname
                or not (url.scheme=="https" or (url.scheme=="http" and url.hostname in ("localhost","127.0.0.1")))):
            raise ValueError("Invalid Discord redirect URI")
        return cls(*values)

    def identity(self, code, verifier):
        with httpx.Client(timeout=10) as client:
            response = client.post(API+"/oauth2/token", auth=(self.client_id,self.secret),
                                   data=dict(grant_type="authorization_code",code=code,
                                             redirect_uri=self.redirect,code_verifier=verifier))
            response.raise_for_status()
            token = response.json()["access_token"]
            profile = client.get(API+"/users/@me", headers={"Authorization":"Bearer "+token})
            profile.raise_for_status()
            uid = profile.json()["id"]
            if not isinstance(uid,str) or not re.fullmatch(r"[1-9][0-9]{0,19}", uid):
                raise ValueError("Invalid identity")
            return uid


def resolve(db, uid, session, now):
    row = db.execute("SELECT username FROM discord_identities WHERE discord_id=?", (uid,)).fetchone()
    if session:
        local = db.execute("SELECT username FROM sessions WHERE digest=? AND expires>?", (session,now)).fetchone()
        if not local or (row and row[0] != local[0]):
            raise ValueError("Invalid account link")
        username = local[0]
    elif row:
        username = row[0]
    else:
        username = "dc-" + secrets.token_hex(8)
        # Legacy schema requires both columns. Password login explicitly excludes these rows.
        db.execute("INSERT INTO accounts(username,salt,scryptV1) VALUES(?,?,?)",
                   (username,secrets.token_bytes(16),secrets.token_bytes(64)))
    if row:
        db.execute("UPDATE discord_identities SET last_login=? WHERE discord_id=?", (now,uid))
    else:
        db.execute("INSERT INTO discord_identities VALUES(?,?,?,?,?)", (uid,username,now,now,int(not session)))
    return username


def install_discord(router, store, config, limit, bearer, issue, cookie_name):
    import base64
    import hashlib
    import sqlite3
    secure = config.redirect.startswith("https://")
    cookie = dict(httponly=True, secure=secure, samesite="lax", path=PATH)

    def start(request, response, session=None, remember=False):
        if str(request.base_url).rstrip("/") + PATH + "/callback" != config.redirect:
            raise HTTPException(400, "Open the site at its configured Discord origin")
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        now = int(time())
        with store.connect(write=True) as db:
            db.execute("DELETE FROM discord_flows WHERE expires<=?", (now,))
            db.execute("DELETE FROM discord_handoffs WHERE expires<=?", (now,))
            if session and not db.execute("SELECT 1 FROM sessions WHERE digest=? AND expires>?", (session,now)).fetchone():
                raise HTTPException(401, "Sign in first")
            db.execute("INSERT INTO discord_flows VALUES(?,?,?,?,?)", (digest(state),digest(verifier),session,now+600,int(remember)))
        response.set_cookie("pvm_flow",verifier,max_age=600,**cookie)
        response.headers.update(HEADERS)
        return {"url":"https://discord.com/oauth2/authorize?"+urlencode(dict(
            client_id=config.client_id,redirect_uri=config.redirect,response_type="code",scope="identify",
            state=state,code_challenge=challenge,code_challenge_method="S256"))}

    @router.post("/discord/start", dependencies=[Depends(limit)])
    def begin(request: Request, response: Response, remember: bool=False):
        return start(request,response,remember=remember)

    @router.post("/discord/link", dependencies=[Depends(limit)])
    def link(request: Request, response: Response, token=Depends(bearer)):
        return start(request,response,digest(token))

    @router.get("/discord/callback")
    def callback(request: Request, state: str="", code: str=""):
        failed = RedirectResponse("/?discord=failed",303,headers=HEADERS)
        verifier = request.cookies.get("pvm_flow","")
        if not verifier or not state or not code:
            return failed
        with store.connect(write=True) as db:
            flow = db.execute("""DELETE FROM discord_flows WHERE state_hash=? AND browser_hash=?
                                 AND expires>? RETURNING link_session,remember""",
                              (digest(state),digest(verifier),int(time()))).fetchone()
        if not flow:
            return failed
        try:
            uid = config.identity(code,verifier)
            ticket = secrets.token_urlsafe(32)
            now = int(time())
            with store.connect(write=True) as db:
                username = resolve(db,uid,flow[0],now)
                db.execute("INSERT INTO discord_handoffs VALUES(?,?,?,?)", (digest(ticket),username,now+60,flow[1]))
        except (httpx.HTTPError,ValueError,TypeError,KeyError,sqlite3.IntegrityError):
            return failed
        response = RedirectResponse("/?discord=finish",303,headers=HEADERS)
        response.delete_cookie("pvm_flow",path=PATH)
        response.set_cookie("pvm_ticket",ticket,max_age=60,**cookie)
        return response

    @router.post("/discord/finish")
    def finish(request: Request, response: Response):
        if request.headers.get("X-PvM-Login") != "discord":
            raise HTTPException(401, "Discord login required")
        with store.connect(write=True) as db:
            row = db.execute("DELETE FROM discord_handoffs WHERE digest=? AND expires>? RETURNING username,remember",
                             (digest(request.cookies.get("pvm_ticket","")),int(time()))).fetchone()
            if not row:
                raise HTTPException(401, "Discord login expired")
            response.delete_cookie("pvm_ticket",path=PATH)
            return issue(db,row[0],response,remember=bool(row[1]),previous=request.cookies.get(cookie_name))
