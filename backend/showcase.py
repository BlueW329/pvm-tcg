"""Private, temporary loopback showcase. Run with python -m backend.showcase."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch
from uuid import uuid4

import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont, ImageOps
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import catalogue
from backend.accounts import digest
from backend.collection import Collection
from backend.local import FIXTURE, ROOT, make_app
from backend.recovery import verify
from backend.settle_league import settle

ROSTER = {
    "Noir": ("Nightfall", "Captain"),
    "Ash": ("Nightfall", "Player"),
    "Ember": ("Dawn Guard", "Captain"),
    "Mimi": ("Dawn Guard", "Organiser"),
}


def image_bytes(image):
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def illustration(tile, size):
    with Image.open(ROOT / "participant/art.webp") as sheet:
        x, y = tile % 4, tile // 4
        crop = sheet.crop((x*256, round(y*1024/3), (x+1)*256, round((y+1)*1024/3)))
        return ImageOps.fit(crop.convert("RGB"), size, Image.Resampling.LANCZOS)


def designs(store, directory):
    """Make sample Studio exports from the bundled practice illustrations."""
    data = json.loads(catalogue.BASE.read_text("utf8"))
    for number in (1, 4, 57, 110):
        key = f"base-{number:03}"
        card = data["designs"][key]
        title = card.get("title") or data["encounters"][card["encounter_ids"][0]]
        front = illustration(card["art"], (420, 588))
        back = Image.new("RGB", front.size, "#101c32")
        gold = "#f4d395"
        for face in (front, back):
            d = ImageDraw.Draw(face)
            if face is front:
                d.rectangle((0, 490, 420, 588), fill="#101c32")
                d.text((210, 524), title, font=ImageFont.load_default(size=min(26, 550//len(title))),
                       fill=gold, anchor="mm")
                d.text((210, 557), f'{card["material"]}   /   {card["rank"]} of {card["suit"]}',
                       font=ImageFont.load_default(size=17), fill="white", anchor="mm")
            else:
                for r in range(50, 181, 10):
                    d.polygon([(210,294-r),(210+r,294),(210,294+r),(210-r,294)], outline="#856947")
                d.rectangle((21,262,399,326), fill="#101c32")
                d.text((210,294), "WINTER CLAN LEAGUE", font=ImageFont.load_default(size=27),
                       fill=gold, anchor="mm")
            for offset in (6, 14):
                d.rounded_rectangle((offset,offset,419-offset,587-offset),radius=13,outline=gold,width=3)
        asset = dict(format="pvm-design-1", designId=key, layout="bleed",
                     frame=card.get("frame",card["material"]),
                     fields={k:card[k] for k in ("rank","suit","number","flavour")})
        for name, image in (("front",front),("back",back),("thumb",front.resize((210,294)))):
            asset[name] = "data:image/png;base64," + base64.b64encode(image_bytes(image)).decode()
        path = directory / (key+".json")
        path.write_text(json.dumps(asset), encoding="utf8")
        catalogue.install(store, path)


def screenshot(name, stamp):
    image = Image.new("RGB",(900,400),"#101c32")
    image.paste(illustration(0,(290,360)),(20,20))
    draw = ImageDraw.Draw(image)
    for y, size, content in [(57,20,"SYNTHETIC DROP   /   SHOWCASE"),(118,38,"TzKal-Zuk"),
                             (186,27,f"{name} received a sword piece"),(305,21,stamp)]:
        draw.text((345,y),content,font=ImageFont.load_default(size=size),fill="#f4d395" if y!=186 else "white")
    return image_bytes(image)


def seed(store, app, directory):
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=4)

    def stamp(days):
        return (start+timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")

    tokens = {name: secrets.token_urlsafe(32) for name in ROSTER}
    with store.connect(write=True) as db:
        db.execute("INSERT INTO teams VALUES('Showcase')")
        for name, token in tokens.items():
            db.execute("INSERT INTO players VALUES(?, 'Showcase')",(name,))
            db.execute("INSERT INTO characters VALUES(?,?)",("char-"+name,name))
            db.execute("INSERT INTO verified_names VALUES(?,?,?)",(name,"char-"+name,int(time())))
            db.execute("INSERT INTO accounts(username,playerId) VALUES(?,?)",(name,name))
            db.execute("INSERT INTO discord_identities VALUES(?,?,0,0,1)",("demo-"+name,name))
            db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),name,int(time())+86400*14))
        db.execute("INSERT INTO competition_admins VALUES('Mimi')")
    designs(store,directory)
    with TestClient(app,base_url="http://127.0.0.1/api/v1/") as client:
        def post(name, path, /, **body):
            r = client.post(path, headers={"Authorization":"Bearer "+tokens[name]},
                               json=body)
            if r.is_error: raise ValueError(r.text)
            return r.json()

        with patch("backend.events.now",return_value=stamp(-2)), patch.dict(os.environ,PVM_DISCOVERY_RULES=""):
            event = post("Mimi","events",name="Winter Clan League",closes=stamp(-1),
                         start=stamp(0),end=stamp(14),dual=True)["id"]
            client.headers["X-PvM-Event"] = event
            for name in ROSTER:
                post(name,f"events/{event}/register",answers={})
        with store.connect(write=True) as db:
            for name,(team,role) in ROSTER.items():
                db.execute("INSERT OR IGNORE INTO event_teams VALUES(?,?)",(event,team))
                db.execute("UPDATE registrations SET team=? WHERE eventId=? AND playerId=?",(team,event,name))
                if role=="Captain":
                    db.execute("INSERT INTO league_roles VALUES(?,?,?)",(event,name,team))

        # Seed history before the server starts. Runtime commands use the actual clock and rules.
        with patch("backend.events.now",return_value=stamp(2)):
            for name in ROSTER:
                for i, numbers in enumerate(((1,2,3),(4,5,6),(7,8,9),(10,11,12),(13,14,15),
                                             (54,57,110),(160,209,59),(9,9,9),(4,57,110,261))):
                    cards = [f"base-{n:03}" for n in numbers]
                    drop = dict(FIXTURE["drop"],characterId="char-"+name,sourceId=f"{name}-{i}",
                                occurredAt=stamp(1),receivedAt=stamp(2))
                    paths = ["native"]*3 + (["joker"] if len(cards)==4 else [])
                    with patch("backend.discovery.reward",return_value=(cards,paths)):
                        pack = store.accept(drop,evidence="fixture",rule="standard-v1")["id"]
                    if i < 7:
                        store.open_pack(name,pack)
            for name in ("Noir","Ember"):
                league = client.get("league",headers={"Authorization":"Bearer "+tokens[name]}).raise_for_status().json()
                post(name,"league",action="submit",round=1,ids=league["suggestedHand"]["ids"])
        if settle(store)!=2:
            raise RuntimeError("Round 1 failed to settle")
        post("Mimi","league",action="visibility",mode="full",breakdown=True)
        for i,name in enumerate(ROSTER):
            when=stamp(3+i/10)
            key=uuid4().hex
            claim=dict(id=key,revision=0,encounter="tzkal-zuk",item="Sword piece",quantity=1,
                       occurredAt=when,notes="Showcase sample")
            client.post("claims/upload",headers={"Authorization":"Bearer "+tokens[name]},
                        data={"claim":json.dumps(claim)},
                        files={"image":("sample.png",screenshot(name,when),"image/png")}).raise_for_status()
            if name in ("Noir","Ember"):
                post("Mimi",f"claims/{key}/review",action="approve",revision=1)
    verify(store.path)
    return tokens


def showcase(directory):
    store = Collection(directory/"showcase.sqlite")
    game = make_app(store,{})
    tokens = seed(store,game,directory)
    shell = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    shell.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost"])
    client = ROOT/"participant"
    source = (client/"site.js").read_text("utf8")
    page = (client/"index.html").read_text("utf8").replace('data-mode="demo"','data-mode="server"')
    options = "".join(f'<option value="{name}">{name} · {role} · {team}</option>'
                      for name,(team,role) in ROSTER.items())
    switch = f"""<div style="background:#122236;text-align:center;padding:8px;color:#edca89">
    <label>LOCAL SHOWCASE &nbsp; <select id="persona" style="background:#08121f;padding:5px;border-radius:4px;max-width:95%"
    onchange="location.search='?as='+this.value">{options}</select></label></div>"""
    page = page.replace("<body>","<body>"+switch)

    @shell.get("/")
    def home():
        return HTMLResponse(page)

    @shell.get("/participant/site.js")
    def entry():
        boot = """
  const picker = document.getElementById('persona');
  if (picker) {
    const sessions = SESSIONS;
    const name = new URLSearchParams(location.search).get('as');
    picker.value = Object.hasOwn(sessions,name) ? name : 'Noir';
    state.token = sessions[picker.value];
    await refresh();
    return;
  }
""".replace("SESSIONS",json.dumps(tokens))
        js = source.replace("  await loadCatalogue();","  await loadCatalogue();"+boot)
        js = js.replace("if(!demo&&location.hash)", "if($('persona')){location.href='/';return}if(!demo&&location.hash)")
        return Response(js,media_type="text/javascript",headers={"Cache-Control":"no-store"})

    shell.mount("/",game)
    return shell


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",default=8001,type=int)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="pvm-showcase-") as temp:
        uvicorn.run(showcase(Path(temp)),host="127.0.0.1",port=args.port,access_log=False)
