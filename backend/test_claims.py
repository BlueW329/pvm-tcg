from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

from backend import test_pilot
from backend.competition import review,trade
from backend.evidence import files
from backend.moderation import set_role
from backend.recovery import verify


def picture(color="red"):
    buf=BytesIO()
    Image.new("RGB",(800,400),color).save(buf,"PNG")
    return buf.getvalue()


class Claims(unittest.TestCase):
    restart=test_pilot.PilotTests.restart
    link=test_pilot.PilotTests.link

    def setUp(self):
        test_pilot.PilotTests.setUp(self)
        self.admin=self.link(111,"Lead")
        self.hero=self.link(222,"Hero")
        self.mod=self.link(333,"Judge")
        set_role(self.store,"Lead","admin")
        body=dict(name="Pilot",closes="2090-01-01T00:00:00Z",start="2090-01-02T00:00:00Z",end="2090-01-03T00:00:00Z")
        self.event=self.client.post("events",headers=self.admin,json=body).json()
        self.eventId=self.event["id"]
        for h in (self.hero,self.mod,self.admin):
            h["X-PvM-Event"]=self.eventId
            self.client.post("events/"+self.eventId+"/register",headers=h,json={"answers":{}}).raise_for_status()
        self.pid=self.player(self.hero)
        self.mid=self.player(self.mod)
        clock=patch("backend.events.now",return_value="2090-01-02T01:00:00Z")
        self.clock=clock.start()
        self.addCleanup(clock.stop)
        self.role(self.mid)

    def player(self,h):
        return self.client.get("me",headers=h).json()["playerId"]

    def role(self,p,grant=True):
        self.client.post("claims/role/"+p,headers=self.admin,json=dict(grant=grant,reason="Staffing")).raise_for_status()

    def upload(self,h=None,image=None,**change):
        body=dict(id=uuid4().hex,revision=0,encounter="tzkal-zuk",item="Sword piece",quantity=2,
                  occurredAt=self.event["start"],notes="check")
        body.update(change)
        return self.client.post("claims/upload",headers=h or self.hero,data={"claim":json.dumps(body)},
                      files={"image":("screen.png",image or picture(),"image/png")})

    def decide(self,key,h=None,**change):
        return self.client.post("claims/"+key+"/review",headers=h or self.mod,
                                json={"action":"approve","revision":1,**change})

    def batch(self,**body):
        return self.client.post("claims/batch",headers=self.admin,json=body)

    def confirm(self,preview,**body):
        return self.batch(**body,token=preview["token"],confirmation=preview["phrase"],reason="Audit")

    def test_racing_approvals_and_provenance(self):
        key=self.upload().raise_for_status().json()["id"]
        self.assertEqual(self.decide(key,self.hero).status_code,403)
        # Use separate authenticated requests against the same SQLite file.
        # Either reviewer may win, but the saved provenance must identify that winner.
        with ThreadPoolExecutor(2) as pool:
            outcomes=list(pool.map(lambda h:self.decide(key,h),[self.mod,self.admin]))
        self.assertEqual(sorted(r.status_code for r in outcomes),[200,409])
        self.assertEqual(self.decide(key).status_code,409)
        pack,=self.store.pending(self.pid)
        self.assertEqual(pack["earnedAt"],self.event["start"])
        card,=self.store.open_pack(self.pid,pack["id"])["copies"]
        self.assertEqual(card["verifiedBy"],"Judge" if outcomes[0].is_success else "Lead")
        self.assertEqual(card["submissionId"],key)
        self.assertEqual(card["source"],"TzKal-Zuk")
        self.assertEqual(card["verifiedAt"],self.clock.return_value)
        self.assertEqual(self.restart().get("binder",headers=self.hero).json()["copies"],[card])
        self.assertEqual(verify(self.root/"pilot.sqlite")["copies"],1)

    def test_permissions_duplicates_more_evidence_and_self_review(self):
        key=self.upload(self.mod).raise_for_status().json()["id"]
        url="claims/detail/"+key
        self.assertEqual(self.client.get(url,headers=self.hero).status_code,404)
        self.assertEqual(self.client.get("claims?view=queue",headers=self.hero).status_code,403)
        self.assertEqual(self.client.get("claims/admin",headers=self.mod).status_code,403)
        self.decide(key).raise_for_status()
        second=self.upload().json()
        self.assertTrue(second["duplicate"])
        self.assertEqual(self.decide(second["id"]).status_code,409)
        self.decide(second["id"],action="request",reason="Show clock").raise_for_status()
        self.upload(image=picture("blue"),id=second["id"],revision=2).raise_for_status()
        self.assertEqual(self.decide(second["id"],acknowledge=True).status_code,409)
        self.role(self.mid,False)
        self.assertEqual(self.decide(second["id"],revision=3,acknowledge=True).status_code,404)
        self.decide(second["id"],self.admin,revision=3,acknowledge=True).raise_for_status()
        self.assertEqual(len(self.store.pending(self.pid)),1)

    def test_protected_files_and_cleanup(self):
        key=self.upload().json()["id"]
        self.decide(key).raise_for_status()
        pending=self.upload(image=picture("blue")).json()["id"]
        self.upload(image=picture("green")).raise_for_status()
        image=self.client.get("claims/detail/"+key,headers=self.hero).json()["images"][0]["id"]
        url="claims/image/"+key+"/"+image
        self.assertEqual(self.client.get(url+"?original=true",headers=self.mod).content,picture())
        self.role(self.mid,False)
        self.assertEqual(self.client.get(url,headers=self.mod).status_code,404)
        body=dict(action="delete",limit=1)
        self.assertEqual(self.batch(**body).status_code,409)
        self.clock.return_value=self.event["end"]
        preview=self.batch(**body).json()
        self.assertEqual(preview["count"],1)
        self.assertEqual(self.batch(**body,token=preview["token"]).status_code,409)
        self.confirm(preview,**body).raise_for_status()
        # A 404 alone could hide forgotten files. Check the original and the
        # preview on disk as well as the surviving award.
        self.assertFalse(any(f.exists() for f in files(self.store,image)))
        self.assertEqual(self.client.get(url,headers=self.hero).status_code,404)
        self.assertEqual(self.batch(action="delete",limit=0).json()["count"],0)
        self.assertEqual(len(self.store.pending(self.pid)),1)
        self.assertEqual(self.client.get("claims/detail/"+pending,headers=self.hero).json()["status"],"pending")

    def test_banned_verifier_trade_reversal_is_scoped(self):
        for h in (self.hero,self.admin):
            with self.store.connect(write=True) as db:
                db.execute("INSERT OR IGNORE INTO event_teams VALUES(?,?)",(self.eventId,"Green"))
                db.execute("UPDATE registrations SET team='Green' WHERE eventId=? AND playerId=?",
                           (self.eventId,self.player(h)))
        other=self.player(self.admin)
        x=self.decide(self.upload().json()["id"]).json()["packId"]
        y=self.decide(self.upload(self.admin,picture("blue")).json()["id"],self.admin).json()["packId"]
        self.decide(self.upload(image=picture("yellow")).json()["id"]).raise_for_status()
        body=dict(action="revoke",target=self.mid)
        # Opening and trading after the preview changes the impact. The original
        # confirmation must fail even though the number of packs stays constant.
        stale=self.batch(**body).json()
        a=self.store.open_pack(self.pid,x)["copies"][0]["id"]
        b=self.store.open_pack(other,y)["copies"][0]["id"]
        trade(self.store,self.event,self.pid,a,other,b)
        review(self.store,other,self.mid,self.event,reason="Disqualified")
        self.assertEqual(self.client.get("claims?view=queue",headers=self.mod).status_code,403)
        self.assertEqual(self.confirm(stale,**body).status_code,409)
        preview=self.batch(**body).json()
        self.assertEqual(preview["summary"]["packs"],2)
        self.assertEqual(preview["summary"]["trades"],1)
        self.confirm(preview,**body).raise_for_status()
        self.assertEqual(self.batch(**body).json()["count"],0)
        self.assertEqual(self.store.pending(self.pid),[])
        self.assertEqual(self.store.binder(self.pid)["copies"],[])
        self.assertEqual([c["id"] for c in self.store.binder(other)["copies"]],[b])
        self.assertEqual(verify(self.root/"pilot.sqlite")["copies"],1)

    def test_reject_invalid_images_and_timestamps(self):
        self.assertEqual(self.upload(image=b"not an image").status_code,422)
        self.assertEqual(self.upload(occurredAt=self.event["end"]).status_code,422)
        self.assertEqual(self.upload(occurredAt="2090-01-02T02:00:00Z").status_code,422)
        self.assertEqual(self.upload(encounter="fake").status_code,422)
        self.assertFalse(self.store.pending(self.pid))

    def test_multi_card_revoke_after_reforging(self):
        from backend.economy import DEFAULTS
        with self.store.connect(write=True) as db:
            db.execute("INSERT INTO event_teams VALUES(?, 'Green')", (self.eventId,))
            db.execute("UPDATE registrations SET team='Green' WHERE eventId=?", (self.eventId,))
        self.client.post("league",headers=self.admin,json=dict(action="enable",rules=DEFAULTS)).raise_for_status()
        with patch("backend.league.reward",return_value=["base-001"]*3):
            pack=self.decide(self.upload().json()["id"]).raise_for_status().json()["packId"]
        copies=self.store.open_pack(self.pid,pack)["copies"]
        result=self.client.post("league",headers=self.hero,json=dict(action="reforge",recipe="targeted",
            ids=[c["id"] for c in copies],round=1)).raise_for_status().json()
        uid=result["receipt"]["id"]
        self.assertEqual(self.store.binder(self.pid)["copies"][0]["id"],uid)
        self.assertEqual(self.store.open_pack(self.pid,pack)["copies"],copies)
        self.assertEqual(verify(self.root/"pilot.sqlite")["copies"],1)
        body=dict(action="revoke",target=self.mid)
        preview=self.batch(**body).raise_for_status().json()
        self.assertEqual(preview["summary"]["packs"],1)
        self.assertEqual(preview["summary"]["cards"],3)
        self.confirm(preview,**body).raise_for_status()
        self.assertEqual(self.store.binder(self.pid)["copies"],[])
        self.assertEqual(verify(self.root/"pilot.sqlite")["copies"],0)
