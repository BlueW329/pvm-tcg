"""Paired league scenarios using real sessions and two on-disk databases."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

from backend import test_paired
from backend.accounts import verified_character
from backend.collection import Collection
from backend.local import FIXTURE
from backend.recovery import snapshot, verify
from backend.settle_league import settle


class TeamActions(TestCase):
    restart = test_paired.Paired.restart
    link = test_paired.Paired.link
    player = test_paired.Paired.player
    move = test_paired.Paired.move
    upload = test_paired.Paired.upload
    decide = test_paired.Paired.decide

    def setUp(self):
        test_paired.Paired.setUp(self)
        test_paired.Paired.use_legacy_settings(self)
        self.move(None,"Red",0)
        self.move(None,"Blue",0,player=self.player(self.admin))
        self.call(self.admin,"role",player=self.player(self.admin),grant=True)
        self.call(self.admin,"role",player=self.pid,grant=True)
        self.index = 0

    def call(self, actor, action=None, status=200, **args):
        if action:
            response = self.client.post("league",headers=actor,json=dict(action=action,round=1,**args))
        else:
            response = self.client.get("league",headers=actor)
        self.assertEqual(response.status_code,status,response.text[:300])
        return response.json()

    def award(self, name="Hero", design="base-001", count=1):
        self.index += 1
        drop = dict(FIXTURE["drop"],characterId=verified_character(self.store,name),
                    occurredAt=self.clock.return_value,receivedAt=self.clock.return_value,sourceId=str(self.index))
        with patch("backend.paired.draw",return_value=[design]*count):
            return self.store.accept(drop,evidence="fixture",rule="standard-v1")["id"]

    def ids(self, actor, path="team/binder"):
        return [r["id"] for r in self.client.get(path,headers=actor).raise_for_status().json()["copies"]]

    def exchange(self, x, y):
        offer = self.call(self.hero,"offer",ids=[x],target="Blue",want="base-002")["offers"][-1]
        self.call(self.admin,"accept",ids=[y],offer=offer["id"])
        self.assertEqual(self.call(self.hero)["tokens"],1)
        self.assertEqual(self.call(self.admin)["tokens"],1)

    def test_move_after_exchange(self):
        pack = self.award()
        self.award("Lead","base-002")
        x, = self.ids(self.hero)
        y, = self.ids(self.admin)
        self.store.open_pack(self.pid,pack)
        souvenirs = self.ids(self.hero,"binder")
        self.exchange(x,y)
        self.assertEqual(self.ids(self.hero),[y])
        self.assertEqual(self.ids(self.admin),[x])
        self.assertEqual(self.ids(self.hero,"binder"),souvenirs)
        self.call(self.admin,"submit",ids=[x])
        effects = self.client.get("competition/moves/"+self.pid,headers=self.admin).json()
        self.assertEqual(len(effects["trades"]),1)
        self.assertEqual(effects["hands"],[[1,"Blue"]])
        self.move("Red","Blue",1,False)
        self.assertEqual(self.ids(self.admin),[y])
        self.assertFalse(self.call(self.hero)["captain"])
        self.assertIsNone(self.call(self.admin)["hand"])
        self.assertEqual(self.call(self.admin)["tokens"],2)
        self.assertEqual(self.ids(self.hero,"binder"),souvenirs)
        self.move("Blue","Red",2,False)
        self.assertFalse(self.ids(self.hero))
        self.assertEqual(self.call(self.hero)["tokens"],2)
        verify(self.path)

    def test_forge_trade_restore_and_correct(self):
        packs = [self.award() for _ in range(3)]
        self.award("Lead","base-002")
        ids = self.ids(self.hero)
        y, = self.ids(self.admin)
        for pack in packs:
            self.store.open_pack(self.pid,pack)
        personal = self.ids(self.hero,"binder")
        self.call(self.hero,"reforge",422,recipe="targeted",ids=ids)
        self.call(self.hero,"reforge",422,inventory="team",recipe="targeted",ids=personal)
        x = self.call(self.hero,"reforge",inventory="team",recipe="targeted",ids=ids)["receipt"]["id"]
        self.assertEqual(self.ids(self.hero),[x])
        self.assertEqual(self.ids(self.hero,"binder"),personal)
        self.assertEqual(self.client.get("admin/cards/"+x,headers=self.admin).json()["ingredients"],ids)
        self.assertEqual(self.client.get("admin/cards/"+ids[0],headers=self.admin).json()["consumedBy"],x)
        self.exchange(x,y)
        self.call(self.admin,"role",grant=False,player=self.pid)
        self.call(self.hero,"reforge",403,inventory="team",recipe="targeted",ids=ids)
        self.call(self.hero,"offer",403,ids=[y],target="Blue",want="base-001")
        output = self.call(self.hero,"reforge",recipe="targeted",ids=personal)["receipt"]["id"]
        self.assertEqual(self.ids(self.hero,"binder"),[output])
        self.assertEqual(self.ids(self.hero),[y])
        target = self.root/"snapshot.sqlite"
        snapshot(self.path,target)
        restored = Collection(target)
        self.assertEqual(restored.binder(self.pid,team=True,event=self.event)["copies"][0]["id"],y)
        path = "moderation/awards/"+packs[0]
        effects = self.client.get(path+"/impact",headers=self.admin).raise_for_status().json()
        self.assertEqual(effects["forges"],[x])
        self.assertEqual(len(effects["trades"]),1)
        self.client.post(path+"/reverse",headers=self.admin,json=dict(reason="Wrong",impact=effects)).raise_for_status()
        self.assertEqual(len(self.ids(self.hero)),2)
        self.assertEqual(len(self.ids(self.hero,"binder")),2)
        self.assertEqual(self.ids(self.admin),[y])
        self.assertEqual(self.call(self.admin)["tokens"],2)
        audit = self.client.get("competition/audit?q="+x,headers=self.admin).raise_for_status().json()
        self.assertEqual({e["kind"] for e in audit["entries"]},{"forge","undo"})
        verify(self.path)

    def test_competing_reservations(self):
        self.award(count=3)
        ids = self.ids(self.hero)
        commands = [dict(action="offer",ids=ids[:1],target="Blue",want="base-002"),
                    dict(action="submit",ids=ids[:1]),
                    dict(action="reforge",ids=ids,inventory="team",recipe="targeted")]
        with ThreadPoolExecutor(3) as pool:
            codes = list(pool.map(lambda c:self.client.post("league",headers=self.hero,
                                                           json=dict(c,round=1)).status_code,commands))
        self.assertEqual(codes.count(200),1)
        self.assertTrue(set(codes)<={200,409,422})
        verify(self.path)

    def test_expiry_and_read_only_projection(self):
        self.award(count=3)
        ids = self.ids(self.hero)
        self.call(self.hero,"offer",ids=ids[:1],target="Blue",want="base-002")
        self.call(self.hero,"reforge",422,ids=ids,inventory="team",recipe="targeted")
        self.call(self.hero,"submit",409,ids=ids[:1])
        self.clock.return_value = "2090-01-04T00:00:00Z"
        self.assertEqual(self.call(self.hero)["tokens"],8)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM team_offers").fetchone()[0],"open")
        for _ in range(2):
            settle(self.store)
            self.assertEqual(self.call(self.hero)["tokens"],8)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT status FROM team_offers").fetchone()[0],"expired")

    def test_verifier_revocation_unwinds_chain(self):
        claim = self.upload().raise_for_status().json()["id"]
        with patch("backend.paired.draw",return_value=["base-001"]):
            self.decide(claim,self.admin).raise_for_status()
        self.award("Lead","base-002")
        x, = self.ids(self.hero)
        y, = self.ids(self.admin)
        self.exchange(x,y)
        self.award("Hero","base-002",2)
        ingredients = self.ids(self.hero)
        product = self.call(self.hero,"reforge",recipe="targeted",inventory="team",ids=ingredients)["receipt"]
        offer = self.call(self.hero,"offer",ids=[product["id"]],target="Blue",want="base-001")
        self.call(self.admin,"accept",ids=[x],offer=offer["offers"][-1]["id"])
        body = dict(action="revoke",target=self.player(self.admin))
        preview = self.client.post("claims/batch",headers=self.admin,json=body).raise_for_status().json()
        self.assertEqual(len(preview["summary"]["impact"]["trades"]),2)
        self.client.post("claims/batch",headers=self.admin,json=dict(body,reason="Invalid evidence",
            confirmation=preview["phrase"],token=preview["token"])).raise_for_status()
        self.assertEqual(self.ids(self.admin),[y])
        self.assertCountEqual(self.ids(self.hero),[i for i in ingredients if i!=y])
        self.assertEqual(self.call(self.hero)["tokens"],2)
        self.assertEqual(self.call(self.admin)["tokens"],2)
        verify(self.path)

    def test_ban_and_stale_preview(self):
        self.award()
        self.award("Lead","base-002")
        x, = self.ids(self.hero)
        y, = self.ids(self.admin)
        path = "competition/bans/"+self.pid
        preview = self.client.get(path,headers=self.admin).json()
        self.exchange(x,y)
        self.assertEqual(self.client.post(path,headers=self.admin,
            json=dict(reason="Ban",preview=preview)).status_code,409)
        preview = self.client.get(path,headers=self.admin).json()
        self.client.post(path,headers=self.admin,json=dict(reason="Ban",preview=preview)).raise_for_status()
        self.assertEqual(self.ids(self.admin),[y])
        self.assertEqual(self.call(self.admin)["tokens"],2)
        self.call(self.hero,status=403)
        verify(self.path)

    def test_interrupted_exchange_recovers_once(self):
        self.award()
        self.award("Lead","base-002")
        x, = self.ids(self.hero)
        y, = self.ids(self.admin)
        offer = self.call(self.hero,"offer",ids=[x],target="Blue",want="base-002")["offers"][0]["id"]
        with patch("backend.paired.deliver",side_effect=RuntimeError("power loss")):
            with self.assertRaises(RuntimeError):
                self.call(self.admin,"accept",ids=[y],offer=offer)
        self.assertEqual(self.client.get("https://pilot.example/healthz").status_code,503)
        self.assertEqual(self.ids(self.hero),[y])
        self.assertEqual(self.ids(self.admin),[x])
        self.client = self.restart()
        self.call(self.admin,"accept",409,ids=[y],offer=offer)
        self.assertEqual(self.call(self.admin)["tokens"],1)
        self.assertEqual(self.ids(self.admin),[x])
        self.assertEqual(self.ids(self.hero),[y])
        verify(self.path)

    def test_shared_budget_and_role_revocation(self):
        deputy = self.link(333,"Second")
        deputy["X-PvM-Event"] = self.eventId
        with patch("backend.events.now",return_value="2089-12-01T00:00:00Z"):
            self.client.post(f"events/{self.eventId}/register",headers=deputy,
                             json={"answers":{}}).raise_for_status()
        pid = self.player(deputy)
        self.move(None,"Red",0,False,pid)
        self.call(self.admin,"role",player=pid,grant=True)
        self.award(count=3)
        x,y,z = self.ids(deputy)
        request = dict(target="Blue",want="base-002")
        self.call(self.hero,"offer",ids=[x],**request)
        self.assertEqual(self.call(deputy)["tokens"],1)
        self.call(deputy,"offer",ids=[y],**request)
        self.call(self.hero,"offer",409,ids=[z],**request)
        self.call(self.admin,"role",player=pid,grant=False)
        self.assertEqual(self.call(self.hero)["tokens"],1)
        self.assertEqual([c["id"] for c in self.call(self.hero)["cards"] if c["reserved"]],[x])
        self.call(deputy,"offer",403,ids=[z],**request)

    def test_random_upgrade_is_single_generation(self):
        self.award(count=5)
        ids = self.ids(self.hero)
        product = self.call(self.hero,"reforge",ids=ids,recipe="random",inventory="team")["receipt"]
        self.award(design=product["design"],count=2)
        self.call(self.hero,"reforge",422,ids=self.ids(self.hero),recipe="targeted",inventory="team")
        verify(self.path)
