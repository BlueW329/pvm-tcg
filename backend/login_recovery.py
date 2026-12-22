"""Rebind a verified player after a private in-game challenge."""
import secrets
from time import time
from fastapi import Depends, HTTPException
from pydantic import Field

from backend.events import Input, now, organizer


class RequestCode(Input):
    name: str = Field(min_length=1,max_length=12)


class Confirm(RequestCode):
    code: str = Field(pattern=r"^[a-f0-9]{16}$")
    reason: str = Field(min_length=1,max_length=500)


def install_recovery(router,store,account,identify,limit):
    from backend.accounts import digest, normalize

    @router.post("/recovery/request",dependencies=[Depends(limit)])
    def request_code(body: RequestCode, user=Depends(account)):
        with store.connect(write=True) as db:
            if user["playerId"] or not db.execute("SELECT 1 FROM accounts WHERE username=? AND playerId IS NULL",
                                                 (user["username"],)).fetchone():
                raise HTTPException(409,"Sign in with an unused Discord account")
            try:
                sender=normalize(body.name)
            except ValueError:
                raise HTTPException(422,"Invalid RuneScape name") from None
            target=db.execute("""SELECT c.playerId FROM verified_names v JOIN characters c ON v.characterId=c.id
                                 WHERE v.name=?""",(sender,)).fetchone()
            if not target:
                raise HTTPException(404,"Verified character not found")
            code=secrets.token_hex(8)
            db.execute("DELETE FROM recovery_requests WHERE expires<=? OR username=?",(int(time()),user["username"]))
            db.execute("INSERT INTO recovery_requests VALUES(?,?,?,?)",
                       (user["username"],target[0],digest(code),int(time())+900))
            return dict(code=code,expiresIn=900)

    @router.post("/recovery/confirm",dependencies=[Depends(limit)])
    def confirm(body: Confirm, actor: str=Depends(identify)):
        with store.connect(write=True) as db:
            organizer(db,actor)
            row=db.execute("""
                SELECT r.username AS temporary,r.target,d.discord_id AS replacement,
                       a.username AS original,o.discord_id AS previous,v.name
                FROM recovery_requests r JOIN accounts t ON t.username=r.username AND t.playerId IS NULL
                JOIN discord_identities d ON d.username=t.username
                JOIN accounts a ON a.playerId=r.target LEFT JOIN discord_identities o ON o.username=a.username
                JOIN characters c ON c.playerId=r.target JOIN verified_names v ON v.characterId=c.id
                WHERE r.digest=? AND r.expires>? AND v.name=?
            """,(digest(body.code),int(time()),body.name.replace("_"," "))).fetchone()
            if not row or actor==row["target"]:
                raise HTTPException(409,"Invalid or expired request, or self-recovery")
            # Invalidate both logins and every outstanding challenge for this player.
            for table in ("sessions","link_requests","discord_handoffs"):
                db.execute(f"DELETE FROM {table} WHERE username IN (?,?)",(row["temporary"],row["original"]))
            db.execute("DELETE FROM recovery_requests WHERE target=? OR username=?",(row["target"],row["original"]))
            db.execute("DELETE FROM discord_identities WHERE username=?",(row["original"],))
            db.execute("UPDATE discord_identities SET username=?,linked_at=? WHERE username=?",
                       (row["original"],int(time()),row["temporary"]))
            db.execute("DELETE FROM accounts WHERE username=? AND playerId IS NULL",(row["temporary"],))
            db.execute("""INSERT INTO login_changes(actor,playerId,previousDiscord,newDiscord,reason,created)
                          VALUES(?,?,?,?,?,?)""",(actor,row["target"],row["previous"],row["replacement"],body.reason,now()))
            return dict(name=row["name"],playerId=row["target"])

    @router.get("/recovery/history")
    def history(actor: str=Depends(identify)):
        with store.connect() as db:
            organizer(db,actor)
            rows=db.execute("""SELECT l.id,l.created,l.reason,v.name,av.name AS admin FROM login_changes l
                JOIN characters c ON c.playerId=l.playerId JOIN verified_names v ON v.characterId=c.id
                JOIN characters ac ON ac.playerId=l.actor JOIN verified_names av ON av.characterId=ac.id
                ORDER BY l.id DESC LIMIT 50""")
            return list(map(dict,rows))
