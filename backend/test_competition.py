import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.collection import Collection
from backend.competition import trade
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role
from backend.standings import event_window


class CompetitionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Collection(Path(tmp.name)/"league.sqlite")
        seed(self.store)
        with self.store.connect(write=True) as db:
            for k in "abcd":
                if k in "cd":
                    db.execute("INSERT INTO players VALUES(?, 'test-team')",(k,))
                    db.execute("INSERT INTO characters VALUES(?,?)",(self.char(k),k))
                db.execute("INSERT INTO verified_names VALUES(?,?,0)",("Hero "+k, self.char(k)))
        self.event = event_window("League","2026-12-20T00:00:00Z","2026-12-25T00:00:00Z")
        set_role(self.store, "Hero d", "admin")
        self.client = TestClient(make_app(self.store, {k:self.player(k) for k in "abcd"},self.event),
                                 base_url="http://localhost/api/v1/")
        self.auth = {"Authorization":"Bearer d"}
        self.action = "competition/bans/player-a"

    def char(self,k):
        return "character-"+k if k in "ab" else k*32

    def player(self,k):
        return "player-"+k if k in "ab" else k

    def award(self,k,key,**changes):
        return record_drop(self.store,dict(FIXTURE["drop"],characterId=self.char(k),sourceId=key,**changes))

    def card(self,k,key):
        return self.store.open_pack(self.player(k),self.award(k,key)["id"])["copies"][0]["id"]

    def held(self,k):
        return {c["id"] for c in self.store.binder(self.player(k))["copies"]}

    def ban(self):
        return self.client.post(self.action,headers=self.auth,json={"reason":"Invalid entry"})

    def test_credit_failure_rolls_back_ban_and_trade_history(self):
        a,b = self.card("a","first"), self.card("b","second")
        trade(self.store,self.event,"player-a",a,"player-b",b)
        with self.store.connect(write=True) as db:
            db.execute("""CREATE TRIGGER fail_credit BEFORE INSERT ON trade_credits
                          BEGIN SELECT RAISE(ABORT,'credit failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "credit failure"):
            self.ban()
        self.assertEqual(self.held("a"),{b})
        self.assertEqual(self.held("b"),{a})
        with self.store.connect(write=True) as db:
            for table in ("competition_bans","trade_undo","trade_credits","award_reversals"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0],0)
            db.execute("DROP TRIGGER fail_credit")
        self.assertEqual(self.ban().json()["bonuses"],1)
        self.assertEqual(self.held("b"),{b})


    def test_chain_independent_trade_late_sync_and_retry(self):
        a,b,c,d,e = [self.card(k,str(i)) for i,k in enumerate("abcbd")]
        pending = self.award("a","pending")
        earlier = self.award("a","past",occurredAt="2026-12-19T23:59:59Z")
        trade(self.store,self.event,"player-a",a,"player-b",b)
        trade(self.store,self.event,"player-b",a,"c",c)
        trade(self.store,self.event,"player-b",d,"d",e)
        self.assertEqual(self.held("c"),{a})
        preview = self.client.get(self.action,headers=self.auth).json()
        self.assertEqual((preview["packs"],preview["trades"],preview["bonuses"]),(2,2,3))
        self.assertEqual(self.held("c"),{a})
        self.assertEqual(self.ban().status_code,200)
        self.assertEqual(self.held("a"),set())
        self.assertEqual(self.held("b"),{b,e})
        self.assertEqual(self.held("c"),{c})
        self.assertEqual(self.held("d"),{d})
        self.assertEqual(self.store.pending("player-a"),[earlier])
        with self.assertRaises(LookupError):
            self.store.open_pack("player-a",pending["id"])
        self.assertEqual(self.award("a","late")["state"],"reversed")
        self.assertEqual(self.ban().status_code,409)
        scores = self.client.get("hiscores",headers=self.auth).json()
        self.assertNotIn("Hero a",[x["name"] for x in scores["players"]])
        with self.store.connect() as db:
            credits = dict(db.execute("SELECT playerId,COUNT(*) FROM trade_credits GROUP BY playerId"))
            self.assertEqual(credits,{"c":1,"player-b":2})
            self.assertEqual(db.execute("SELECT count(*) FROM competition_bans").fetchone()[0],1)

    def test_legitimate_payment_can_move_on_even_through_banned_trader(self):
        a,b,c,d = [self.card(k,k) for k in "abcd"]
        invalid = trade(self.store,self.event,"player-b",b,"player-a",a)
        # A pays C with B's legitimate card, which C then passes on to D.
        clean = trade(self.store,self.event,"player-a",b,"c",c)
        later = trade(self.store,self.event,"c",b,"d",d)
        preview = self.client.get(self.action,headers=self.auth).json()
        self.assertEqual((preview["trades"],preview["bonuses"]),(1,1))
        self.assertEqual(self.ban().status_code,200)
        self.assertEqual(self.held("d"),{b})
        self.assertEqual(self.held("c"),{d})
        self.assertEqual(self.held("a"),{c})
        self.assertEqual(self.held("b"),set())
        with self.store.connect() as db:
            self.assertEqual({r[0] for r in db.execute("SELECT id FROM live_swaps")},{clean,later})
            self.assertEqual([tuple(r) for r in db.execute("SELECT tradeId,playerId FROM trade_credits")],
                             [(invalid,"player-b")])

    def test_resold_invalid_copy_does_not_taint_clean_payment(self):
        a,b,c,d = [self.card(k,k) for k in "abcd"]
        trade(self.store,self.event,"player-a",a,"player-b",b)
        trade(self.store,self.event,"player-b",a,"c",c)
        trade(self.store,self.event,"player-b",c,"d",d)
        result = self.ban().json()
        self.assertEqual((result["trades"],result["bonuses"]),(2,3))
        self.assertEqual(self.held("b"),{b,d})
        self.assertEqual(self.held("d"),{c})
        self.assertFalse(self.held("c"))
        with self.store.connect() as db:
            self.assertEqual(dict(db.execute("SELECT playerId,count(*) FROM trade_credits GROUP BY playerId")),
                             {"player-b":2,"c":1})

    def test_permissions_and_event_boundaries(self):
        self.assertEqual(self.client.post(self.action,headers={"Authorization":"Bearer b"},
                                         json={"reason":"no"}).status_code,403)
        self.assertEqual(self.client.post(self.action,headers=self.auth,json={"reason":" "}).status_code,422)
        self.assertEqual(self.ban().status_code,200)
        when = self.event["end"]
        self.assertEqual(self.award("a","after",occurredAt=when,receivedAt=when)["state"],"pending")
        self.assertEqual(self.client.get("competition/roster",headers=self.auth).status_code,200)

    def test_preview_changed_and_manual_reversal(self):
        a,b = self.card("a","swap-a"),self.card("b","swap-b")
        preview = self.client.get(self.action,headers=self.auth).json()
        trade(self.store,self.event,"player-a",a,"player-b",b)
        stale = self.client.post(self.action,headers=self.auth,json={"reason":"Review","preview":preview})
        self.assertEqual(stale.status_code,409)
        self.assertEqual(self.held("a"),{b})
        pack = self.store.binder("player-b")["copies"][0]["packId"]
        path = "moderation/awards/" + pack + "/reverse"
        self.assertEqual(self.client.post(path,headers=self.auth,json={"reason":"Invalid"}).status_code,200)
        self.assertEqual(self.held("b"),{b})
        self.assertFalse(self.held("a"))
        self.assertEqual(self.ban().status_code,200)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM trade_undo").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM trade_credits WHERE playerId='player-b'").fetchone()[0],1)

    def test_audit_traces_only_requested_copy_and_names_credits(self):
        a,b,c,d = [self.card(k,k) for k in "abcd"]
        trade(self.store,self.event,"player-a",a,"player-b",b)
        trade(self.store,self.event,"player-b",a,"c",c)
        trade(self.store,self.event,"player-b",c,"d",d)
        self.ban()
        def find(**params):
            return self.client.get("competition/audit",headers=self.auth,params=params).json()["entries"]
        self.assertEqual(len(find(q=a)),3)
        self.assertEqual(len(find(kind="undo",q="hErO B")),2)
        self.assertEqual(len(find(q="Invalid entry")),4)
        kept, = find(kind="trade",q=c)
        self.assertEqual((kept["second"],kept["credits"],kept["reason"]),("Hero d",[],None))
        undo, = find(kind="undo",q=c)
        self.assertEqual(undo["moderator"],"Hero d")
        self.assertEqual(set(undo["credits"]),{"Hero b","Hero c"})
        self.assertEqual([(r["collector"],r["revoked"]) for r in undo["cards"]],[("Hero a",1),("Hero c",0)])
        self.assertIn(undo,find(q=undo["cards"][0]["title"]))
        self.assertEqual(find(kind="ban")[0]["ref"],undo["ban"])

    def test_audit_scope_and_pagination(self):
        url = "competition/audit"
        set_role(self.store,"Hero c","moderator")
        for who in ("b","c"):
            self.assertEqual(self.client.get(url,headers={"Authorization":"Bearer "+who}).status_code,403)
        earlier = self.award("a","past",occurredAt="2026-12-19T23:59:59Z")
        path = "moderation/awards/"+earlier["id"]+"/reverse"
        self.assertEqual(self.client.post(path,headers=self.auth,json={"reason":"Excluded"}).status_code,200)
        for i in range(26):
            self.award("a",str(i))
        self.ban()
        first = self.client.get(url,headers=self.auth).json()
        last = self.client.get(url+"?offset=25",headers=self.auth).json()
        self.assertTrue(first["more"])
        self.assertFalse(last["more"])
        entries = first["entries"]+last["entries"]
        self.assertEqual(len({r["ref"] for r in entries}),27)
        self.assertTrue(all(r["reason"]=="Invalid entry" for r in entries))

    def test_stored_owner_after_five_thousand_transfers(self):
        from backend.recovery import verify
        a,b = self.card("a","first"), self.card("b","second")
        with self.store.connect(write=True) as db:
            db.executemany("INSERT INTO trade_swaps(starts,ends,a,b,x,y,created) VALUES(?,?,?,?,?,?,?)",
                ((self.event["start"],self.event["end"],"player-a","player-b",x,y,self.event["start"])
                 for x,y in [(a,b),(b,a)]*2500))
            plan = db.execute("EXPLAIN QUERY PLAN SELECT * FROM held_cards WHERE holder='player-a'")
            self.assertIn("current_inventory"," ".join(row[3] for row in plan))
        self.assertEqual(self.held("a"),{a})
        trade(self.store,self.event,"player-a",a,"player-b",b)
        with self.store.connect() as db:
            self.assertEqual(tuple(db.execute("SELECT owner_id,current_owner_id FROM card_copies WHERE copy_id=?",(a,)).fetchone()),
                             ("player-a","player-b"))
        verify(self.store.path)
        self.assertEqual(self.ban().json()["trades"],5001)
        self.assertEqual(self.held("b"),{b})
        verify(self.store.path)

    def test_moves_recheck_access_and_reject_concurrent_changes(self):
        from concurrent.futures import ThreadPoolExecutor
        a,b = self.card("a","first"),self.card("b","second")
        set_role(self.store,"Hero a","moderator")
        url="competition/moves/player-a"
        body=dict(fromTeam="test-team",toTeam="West",version=0,reason="Balance",create=True,
                  start=self.event["start"],end=self.event["end"])
        self.assertEqual(self.client.post(url,headers={"Authorization":"Bearer a"},json=body).status_code,403)
        preview=self.client.get(self.action,headers=self.auth).json()
        def move(team):
            return self.client.post(url,headers=self.auth,json=dict(body,toTeam=team))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(move,("West","East")))
        self.assertEqual(sorted(r.status_code for r in results),[200,409])
        success=next(r.json() for r in results if r.status_code==200)
        self.assertEqual(self.client.post(self.action,headers=self.auth,json={"reason":"stale","preview":preview}).status_code,409)
        self.assertEqual(self.held("a"),{a})
        self.assertEqual([x["id"] for x in self.store.binder("player-b",team=True)["copies"]],[b])
        self.assertEqual(self.client.get("moderation/awards",headers={"Authorization":"Bearer a"}).status_code,403)
        with self.assertRaises(ValueError):
            trade(self.store,self.event,"player-a",a,"player-b",b)
        entry,=self.client.get("competition/audit?kind=move",headers=self.auth).json()["entries"]
        self.assertEqual((entry["fromTeam"],entry["toTeam"],entry["moderator"]),("test-team",success["teamId"],"Hero d"))
        back=dict(body,fromTeam=success["teamId"],toTeam="test-team",create=False,version=success["version"])
        self.assertEqual(self.client.post(url,headers=self.auth,json=back).status_code,200)
        self.assertEqual(move("South").status_code,409)
        self.assertEqual({c["id"] for c in self.store.binder("player-a", team=True)["copies"]}, {b})
        self.assertEqual(self.held("a"), {a})
        with self.assertRaises(ValueError):
            trade(self.store,self.event,"player-a",a,"player-b",b)
        self.assertEqual(self.client.get("moderation/awards",headers={"Authorization":"Bearer a"}).status_code,403)

    def test_upgrade_preserves_prior_swap(self):
        from unittest.mock import patch
        from backend.collection import MIGRATIONS
        from backend.recovery import verify
        path = self.store.path.with_name("prior.sqlite")
        with patch("backend.collection.MIGRATIONS",MIGRATIONS[:9]):
            prior=Collection(path)
            seed(prior)
            with prior.connect(write=True) as db:
                for k in "ab":
                    pack=record_id="prior-"+k
                    db.execute("""INSERT INTO drops(source,sourceId,characterId,itemId,quantity,encounter,
                        occurredAt,receivedAt,evidence) VALUES('manual',?,?,'1',1,'boss',?,?,'test')""",
                        (record_id,self.char(k),self.event["start"],self.event["start"]))
                    drop=db.execute("SELECT last_insert_rowid()").fetchone()[0]
                    db.execute("""INSERT INTO packs(id,playerId,awardKey,rule,earnedAt,openedAt)
                                  VALUES(?,?,?,'v1',?,?)""",
                               (pack,self.player(k),k,self.event["start"],self.event["start"]))
                    db.execute("INSERT INTO pack_drops VALUES(?,?)",(pack,drop))
                    db.execute("INSERT INTO card_copies VALUES(?,?,?,?,?,0)",
                               (k,"base-001",self.player(k),self.event["start"],pack))
                db.execute("INSERT INTO trade_swaps(starts,ends,a,b,x,y,created) VALUES(?,?,?,?,?,?,?)",
                           (self.event["start"],self.event["end"],"player-a","player-b","a","b",self.event["start"]))
        upgraded=Collection(path)
        with upgraded.connect() as db:
            self.assertEqual(dict(db.execute("SELECT copy_id,current_owner_id FROM card_copies")),
                             {"a":"player-b","b":"player-a"})
        verify(path)

    def test_admin_inspector_tracks_uid_not_design(self):
        from backend.catalogue import map_item
        map_item(self.store,"927",1,"Dragon")
        a,b=[self.store.open_pack(self.player(k),self.award(k,"uid-"+k,itemId="927")["id"])["copies"][0]
             for k in "ab"]
        url="admin/cards/"+a["id"]
        set_role(self.store,"Hero c","moderator")
        self.assertEqual(self.client.get(url).status_code,401)
        for k in "ac":
            self.assertEqual(self.client.get(url,headers={"Authorization":"Bearer "+k}).status_code,403)
        self.assertEqual(self.client.get("admin/cards/missing",headers=self.auth).status_code,404)
        trade(self.store,self.event,"player-a",a["id"],"player-b",b["id"])
        for copy,original,current in ((a,"Hero a","Hero b"),(b,"Hero b","Hero a")):
            response=self.client.get("admin/cards/"+copy["id"],headers=self.auth)
            self.assertEqual(response.headers["cache-control"],"no-store")
            row=response.json()
            self.assertEqual((row["copyId"],row["packId"]),(copy["id"],copy["packId"]))
            self.assertEqual((row["designId"],row["number"],row["material"],row["slot"]),("base-209",209,"Dragon",1))
            self.assertEqual((row["collector"],row["owner"],row["eventName"]),(original,current,"League"))
        self.ban()
        revoked=self.client.get(url,headers=self.auth).json()
        self.assertTrue(revoked["reversedAt"])
        self.assertIsNone(revoked["ownerId"])
        self.assertEqual(self.client.get("admin/cards/"+b["id"],headers=self.auth).json()["owner"],"Hero b")
