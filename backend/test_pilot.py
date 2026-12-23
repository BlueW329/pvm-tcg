"""Private pilot rehearsal with temporary data and a simulated identity provider."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit

from uuid import uuid4
from fastapi import HTTPException
from backend.pack_tester import issue
from fastapi.testclient import TestClient

from backend.accounts import approve,verified_character
from backend.discord_login import Discord
from backend.local import FIXTURE,record_drop
from backend.moderation import set_role
from backend.pilot import configured_app,backup
from backend.recovery import verify
from backend.test_identity import signin
from backend.tracker import Tracker


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,dict(PVM_PILOT_IDS="111,222,333",PVM_DISCORD_CLIENT_ID="123",
                        PVM_DISCORD_CLIENT_SECRET="synthetic",PVM_DISCORD_REDIRECT_URI="https://pilot.example/api/v1/discord/callback"))
        env.start()
        self.addCleanup(env.stop)
        self.client=self.restart()
        self.store=self.client.app.state.store

    def restart(self):
        return TestClient(configured_app(self.root),base_url="https://pilot.example/api/v1/")

    def link(self,uid,name):
        h=signin(self.client,uid)
        user=self.client.get("me",headers=h).json()
        code=self.client.post("character",headers=h,json={"name":name}).json()["code"]
        approve(self.store,user["username"],name,code,None)
        return h

    def test_private_host_invites_and_revocation(self):
        self.assertEqual(self.client.get("https://pilot.example/healthz").json(),{"ready":True})
        self.assertEqual(self.client.get("http://pilot.example/").status_code,400)
        self.assertEqual(self.client.get("https://other.example/").status_code,400)
        self.assertIn('data-pilot="enabled"',self.client.get('https://pilot.example/').text)
        for endpoint in ("/studio/","/participant/index.html","/api/v1/tracker","/api/v1/register"):
            self.assertEqual(self.client.get("https://pilot.example"+endpoint).status_code,404)
        self.assertEqual(self.client.post("test-packs/123").status_code,404)
        url=self.client.post("discord/start").json()["url"]
        state=parse_qs(urlsplit(url).query)["state"][0]
        with patch.object(Discord,"identity",return_value="444"):
            reject=self.client.get("discord/callback",params={"state":state,"code":"code"},follow_redirects=False)
        self.assertEqual(reject.headers["location"],"/?discord=invite")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM players").fetchone()[0],0)
        h=signin(self.client,111)
        os.environ["PVM_PILOT_IDS"]="222"
        self.assertEqual(self.restart().get("me",headers=h).status_code,401)
        os.environ["PVM_PILOT_IDS"]=""
        with self.assertRaises(ValueError):
            self.restart()

    def test_retention_prunes_matching_assets_only(self):
        first = backup(self.root)
        expired = Path(str(first)+".assets")
        expired.mkdir()
        (expired/"front.webp").write_bytes(b"fixture")
        unrelated = first.parent/"private.assets"
        unrelated.mkdir()
        for _ in range(14):
            backup(self.root)
        self.assertFalse(first.exists())
        self.assertFalse(expired.exists())
        self.assertTrue(unrelated.is_dir())

    def test_registered_batch_reversal_replay_and_backup(self):
        admin=self.link(111,"Lead")
        player=self.link(222,"Hero")
        outsider=self.link(333,"Outside")
        set_role(self.store,"Lead","admin")
        body=dict(name="Pilot",closes="2090-01-01T00:00:00Z",start="2090-01-02T00:00:00Z",end="2090-01-03T00:00:00Z")
        event=self.client.post("events",headers=admin,json=body).json()
        key=event["id"]
        self.assertTrue(self.client.post(f"events/{key}/register",headers=player,json={"answers":{}}).is_success)
        pid=self.client.get("me",headers=player).json()["playerId"]
        move=dict(fromTeam=None,toTeam="Red",version=0,create=True,reason="Pilot",start=event["start"],end=event["end"])
        self.assertEqual(self.client.post("competition/moves/"+pid,headers=admin,json=move).status_code,200)
        def claim(h):
            return self.client.post("pilot/packs",headers=h)
        self.assertEqual(claim(player).status_code,409)
        with patch("backend.pack_tester.clock",return_value=event["start"]):
            self.assertEqual(claim(outsider).status_code,403)
            oid=self.client.get("me",headers=outsider).json()["playerId"]
            with self.assertRaises(HTTPException) as blocked:
                issue(self.store,oid,uuid4(),None)
            self.assertEqual(blocked.exception.status_code,403)
            with ThreadPoolExecutor(2) as pool:
                a,b=list(pool.map(claim,[player,player]))
            self.assertEqual(a.json(),b.json())
            self.assertEqual(len(a.json()),10)
        self.assertTrue(self.client.get("pilot/packs",headers=player).json()["claimed"])
        with patch("backend.pack_tester.clock",return_value=event["end"]):
            self.assertEqual(claim(player).status_code,409)
        cards=[]
        for pack in a.json():
            result=self.client.post("packs/"+pack+"/open",headers=player).json()
            cards.extend(result["copies"])
        self.assertEqual(len(cards),10)
        self.assertEqual(self.client.get("team/binder",headers=player).json()["copies"],cards)
        self.assertFalse(self.client.get("team/binder",headers=outsider).json()["copies"])
        pack=a.json()[0]
        path="moderation/awards/"+pack+"/reverse"
        self.assertEqual(self.client.post(path,headers=player,json={"reason":"Not allowed"}).status_code,403)
        self.assertEqual(len(self.client.get("moderation/awards",headers=admin).json()),10)
        self.assertEqual(self.client.post(path,headers=admin,json={"reason":"Pilot correction"}).status_code,200)
        self.assertEqual(self.client.post(path,headers=admin,json={"reason":"Retry"}).status_code,409)
        self.assertEqual(len(self.restart().get("team/binder",headers=player).json()["copies"]),9)
        self.assertEqual(verify(backup(self.root))["copies"],9)
        other=self.client.post("events",headers=admin,json={k:v.replace("2090","2091") for k,v in body.items()}).json()
        scoped={**admin,"X-PvM-Event":other["id"]}
        self.assertEqual(self.client.get("moderation/awards",headers=scoped).json(),[])
        path="moderation/awards/"+a.json()[1]+"/reverse"
        self.assertEqual(self.client.post(path,headers=scoped,json={"reason":"Wrong event"}).status_code,404)
        cid=verified_character(self.store,"Outside")
        row=dict(FIXTURE["drop"],characterId=cid,occurredAt=body["start"],receivedAt=body["start"])
        with self.assertRaises(ValueError):
            record_drop(self.store,row)
        tracker=Tracker(self.store,self.root/"test.json")
        for _ in range(2):
            oid=self.client.get("me",headers=outsider).json()["playerId"]
            report=tracker.sync(oid,feed={cid:dict(through=2,records=[dict(row,seq=1)])})
            self.assertEqual((report["outsideRoster"],report["firstMissing"],report["added"]),([1],2,0))
        self.assertFalse(self.store.pending(oid))
