import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.accounts import approve, verified_character
from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role
from backend.recovery import snapshot
from backend.test_identity import provider, signin


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Collection(Path(tmp.name)/"league.sqlite")
        seed(self.store)
        self.directory=Path(tmp.name)/"private"
        self.client=TestClient(make_app(self.store,{},discord=provider(),registration_dir=self.directory),base_url="http://localhost/api/v1/")
        self.admin,self.member,self.other=[signin(self.client,i) for i in [111,222,333]]
        for name,h in zip(("Leader","Hero","Other"),(self.admin,self.member,self.other)):
            username=self.client.get("me",headers=h).json()["username"]
            code=self.client.post("character",headers=h,json={"name":name}).json()["code"]
            approve(self.store,username,name,code,"test-team")
        set_role(self.store,"Leader","admin")
        self.player=self.client.get("me",headers=self.member).json()["playerId"]

    def create(self,year,questions=None):
        data=dict(name="League",start=f"{year}-01-02T00:00:00Z",end=f"{year}-01-05T00:00:00Z",
                  closes=f"{year}-01-01T23:00:00Z",questions=questions or [])
        result=self.client.post("events",headers=self.admin,json=data)
        self.assertEqual(result.status_code,201,result.text)
        return result.json()

    def join(self,event,h,**answers):
        r=self.client.post("events/"+event["id"]+"/register",headers=h,json=dict(answers=answers))
        self.assertEqual(r.status_code,200,r.text)

    def test_isolated_rosters_form_and_file(self):
        first=self.create(2090,["What skill?"])
        second=self.create(2091)
        key=first["id"]
        path="events/"+key
        self.assertEqual(self.client.post("events",headers=self.other,json={k:first[k] for k in ("name","start","end","closes")}).status_code,403)
        self.assertEqual(self.client.post(path+"/register",headers=self.member,json={"answers":{"other":"x"}}).status_code,422)
        self.join(first,self.member,q1="One")
        self.join(second,self.member)
        for event,team in ((first,"Red"),(second,"Blue")):
            headers={**self.admin,"X-PvM-Event":event["id"]}
            body=dict(fromTeam=None,toTeam=team,create=True,version=0,reason="Balance",start=event["start"],end=event["end"])
            r=self.client.post("competition/moves/"+self.player,headers=headers,json=body)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(self.client.post("competition/moves/"+self.player,headers=headers,json=body).status_code,409)
            log=self.client.get("competition/audit?kind=move",headers=headers).json()["entries"]
            self.assertEqual([x["toTeam"] for x in log],[team])
        self.join(first,self.member,q1="Two")
        self.assertEqual(self.client.get(path+"/form",headers=self.other).json()["answers"],{})
        export=json.loads((self.directory/f"submissions-{key}.json").read_text())
        self.assertEqual([r["answers"] for r in export["registrations"]],[{"q1":"Two"}])
        file=path+"/registrations.json"
        self.assertEqual(self.client.get(file,headers=self.other).status_code,403)
        result=self.client.get(file,headers=self.admin)
        self.assertIn("attachment",result.headers["content-disposition"])
        entry,=result.json()["registrations"]
        self.assertEqual((entry["playerId"],entry["team"],entry["answers"]),(self.player,"Red",{"q1":"Two"}))
        with patch("backend.events.now",return_value=first["closes"]):
            self.assertEqual(self.client.post(path+"/register",headers=self.member,json={"answers":{"q1":"late"}}).status_code,409)
        pack=record_drop(self.store,dict(FIXTURE["drop"],characterId=verified_character(self.store,"Hero"),
                         occurredAt=first["start"],receivedAt=first["start"]))
        self.store.open_pack(self.player,pack["id"])
        for event,team,count in ((first,"Red",1),(second,"Blue",0)):
            headers={**self.member,"X-PvM-Event":event["id"]}
            board=self.client.get("hiscores",headers=headers).json()
            self.assertEqual([t["name"] for t in board["teams"]],[team])
            self.assertEqual([p["name"] for p in board["players"]],["Hero"])
            self.assertEqual(len(self.client.get("team/binder",headers=headers).json()["copies"]),count)
        self.assertFalse(self.client.get("team/binder",headers={**self.other,"X-PvM-Event":key}).json()["copies"])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT teamId FROM players WHERE id=?",(self.player,)).fetchone()[0],"test-team")

    def test_rebind_preserves_identity_and_invalidates_sessions(self):
        event=self.create(2090)
        self.join(event,self.member)
        pack=record_drop(self.store,dict(FIXTURE["drop"],characterId=verified_character(self.store,"Hero")))
        before=self.store.open_pack(self.player,pack["id"])["copies"]
        new=signin(self.client,444)
        self.assertEqual(self.client.post("recovery/request",headers=self.other,json={"name":"Hero"}).status_code,409)
        code=self.client.post("recovery/request",headers=new,json={"name":"Hero"}).json()["code"]
        body=dict(name="Hero",code=code,reason="Verified in game")
        def confirm(h,**kw):
            return self.client.post("recovery/confirm",headers=h,json=dict(body,**kw))
        self.assertEqual(confirm(self.other).status_code,403)
        self.assertEqual(confirm(self.admin,name="Other").status_code,409)
        self.assertEqual(confirm(self.admin).status_code,200)
        self.assertEqual(confirm(self.admin).status_code,409)
        for h in (new,self.member):
            self.assertEqual(self.client.get("me",headers=h).status_code,401)
        fresh=TestClient(self.client.app,base_url="http://localhost/api/v1/",client=("127.0.0.3",3000))
        restored=signin(fresh,444)
        self.assertEqual(self.client.get("me",headers=restored).json()["playerId"],self.player)
        self.assertEqual(self.client.get("binder",headers=restored).json()["copies"],before)
        self.assertTrue(self.client.get("events",headers=restored).json()["events"][0]["submitted"])
        self.assertIsNone(self.client.get("me",headers=signin(fresh,222)).json()["playerId"])
        self.assertEqual(self.client.get("recovery/history",headers=self.admin).json()[0]["name"],"Hero")
        snapshot(self.store.path,self.store.path.with_name("backup.sqlite"))

    def test_expired_request_and_already_linked_replacement(self):
        new=signin(self.client,445)
        code=self.client.post("recovery/request",headers=new,json={"name":"Hero"}).json()["code"]
        body=dict(name="Hero",code=code,reason="Lost access")
        with patch("backend.login_recovery.time",return_value=10**10):
            self.assertEqual(self.client.post("recovery/confirm",headers=self.admin,json=body).status_code,409)
        claim=self.client.post("character",headers=new,json={"name":"Fourth"}).json()["code"]
        new_name=self.client.get("me",headers=new).json()["username"]
        approve(self.store,new_name,"Fourth",claim,None)
        self.assertEqual(self.client.post("recovery/confirm",headers=self.admin,json=body).status_code,409)
        self.assertEqual(self.client.get("me",headers=self.member).json()["playerId"],self.player)

    def test_signup_without_questions_and_no_team_leak_on_missing_header(self):
        event=self.create(2090)
        self.join(event,self.member)
        self.assertEqual(self.client.get("team/binder",headers=self.member).json()["copies"],[])
        board=self.client.get("hiscores",headers=self.member).json()
        self.assertEqual(board["event"]["id"],event["id"])
        self.assertEqual(board["teams"],[])
        self.assertEqual(len(board["players"]),1)
        self.assertEqual(self.client.get("moderation/awards",headers=self.admin).status_code,403)
