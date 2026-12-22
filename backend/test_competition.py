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
