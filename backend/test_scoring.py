"""Scored two-pack competitions through the production API and both stores."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch

from backend import scoring, test_paired
from backend.accounts import verified_character
from backend.economy import JOKERS, SET, STANDARD
from backend.local import FIXTURE
from backend.recovery import verify
from backend.settle_league import settle


def four(tier):
    return [STANDARD[13,s,tier] for s in SET["suits"]]


class Rules(TestCase):
    def test_collection_and_ties(self):
        full = list(STANDARD.values()) + JOKERS
        self.assertEqual(scoring.binder(full*2)["binder"], 1461+66)
        self.assertEqual(scoring.binder([JOKERS[0], JOKERS[1]])["binder"], 5)
        rows = scoring.board({"A":[],"B":[],"C":full},dict(A=0,B=0,C=0),[],None,
                             False,dict(mode="positions",breakdown=False))
        self.assertEqual([(r["team"],r["position"]) for r in rows],[("C",1),("A",2),("B",2)])

    def test_overlap_wildcards_and_floor(self):
        for tier in range(5):
            cards = four(tier)+[JOKERS[0]]
            self.assertEqual(scoring.hand(cards)["value"],14+4*tier)
        royal = [STANDARD[r,"Hearts",0] for r in range(10,15)]
        low = [STANDARD[r,s,1] for r,s in zip([2,4,6,9,13],list(SET["suits"])+["Spades"])]
        self.assertGreater(scoring.hand(royal)["value"],scoring.hand(low)["value"])
        self.assertEqual(scoring.hand(royal[:4]+[JOKERS[0]])["value"],10)
        self.assertEqual(scoring.hand(four(3)[:3]+four(0)[3:]+[JOKERS[0]])["value"],14)
        for bad in [royal[:4],royal[:3]+JOKERS[:2],royal[:4]+[royal[0]]]:
            with self.assertRaises(ValueError):
                scoring.hand(bad)


class Competition(TestCase):
    restart = test_paired.Paired.restart
    link = test_paired.Paired.link
    player = test_paired.Paired.player
    move = test_paired.Paired.move

    def setUp(self):
        test_paired.Paired.setUp(self)
        self.client.post(f"events/{self.eventId}/release-jokers", headers=self.admin,
                         json=dict(reason="Scoring fixture")).raise_for_status()
        self.index = 0
        self.round = 1
        self.move(None, "Red", 0)
        self.move(None, "Blue", 0, player=self.player(self.admin))
        for actor in (self.hero,self.admin):
            self.call(self.admin,"role",player=self.player(actor),grant=True)

    def call(self, actor, action=None, status=200, **args):
        if action:
            response = self.client.post("league",headers=actor,json=dict(action=action,round=self.round,**args))
        else:
            response = self.client.get("league?spoilers=true",headers=actor)
        self.assertEqual(response.status_code,status,response.text[:300])
        return response.json()

    def award(self, cards, name="Hero"):
        self.index += 1
        drop = dict(FIXTURE["drop"],characterId=verified_character(self.store,name),
                    occurredAt=self.clock.return_value,receivedAt=self.clock.return_value,sourceId=str(self.index))
        with patch("backend.discovery.reward",return_value=(cards,["native"]*len(cards))):
            pack = self.store.accept(drop,evidence="fixture",rule="standard-v1")["id"]
        with self.store.connect() as db:
            team = db.execute("SELECT teamPack FROM paired_awards WHERE personal=?",(pack,)).fetchone()[0]
        return pack, [f"{team}-{i}" for i in range(len(cards))]

    def reverse(self, pack):
        url = "moderation/awards/"+pack
        impact = self.client.get(url+"/impact",headers=self.admin).raise_for_status().json()
        self.client.post(url+"/reverse",headers=self.admin,json=dict(reason="Invalid",impact=impact)).raise_for_status()

    def test_creation_controls(self):
        event = dict(name="Settings", closes="2091-01-01T00:00:00Z", start="2091-01-02T00:00:00Z",
                     end="2091-01-16T00:00:00Z", dual=True, dailyTokens=4, tokenCap=3, refundHours=36)
        self.assertEqual(self.client.post("events",headers=self.admin,json=event).status_code,422)
        event["tokenCap"] = 15
        key = self.client.post("events",headers=self.admin,json=event).raise_for_status().json()["id"]
        rules = self.call(dict(self.admin, **{"X-PvM-Event":key}))["rules"]
        self.assertEqual((rules["tokens"],rules["cap"],rules["refundHours"]),(4,15,36))

    def test_board_modes_and_public_settlement(self):
        # Existing scored competitions retain their original one-round cooldown.
        with self.store.connect(write=True) as db:
            db.execute("DELETE FROM collector_events WHERE event=?", (self.eventId,))
            db.execute("""UPDATE leagues SET rules=json_set(json_remove(rules,'$.exhaustAll'),
                          '$.cooldown',1) WHERE event=?""", (self.eventId,))
        pack, ids = self.award(four(0))
        _, extra = self.award([JOKERS[0],"base-001","base-002"])
        ids.append(extra[0])
        self.call(self.hero,"visibility",403,mode="full")
        self.call(self.hero,"submit",422,ids=ids[:4])
        self.assertEqual(self.call(self.hero,"preview",ids=ids)["value"],14)
        self.call(self.hero,"submit",ids=ids)
        self.assertFalse(self.call(self.admin)["history"])
        self.call(self.hero,"withdraw")
        self.call(self.hero,"submit",ids=ids)
        self.clock.return_value = "2090-01-04T00:00:00Z"
        self.round = 2
        public = self.call(self.hero)
        self.assertEqual(public["history"][0]["points"],14)
        self.assertEqual(self.call(self.admin)["history"][0]["designs"],four(0)+[JOKERS[0]])
        self.assertEqual(public["standings"][0],dict(team="Blue",mine=False))
        self.assertNotIn("position", public["standings"][1])
        self.assertEqual(public["standings"][1]["total"],37)
        with self.store.connect() as db:
            self.assertIsNone(db.execute("SELECT points FROM league_hands").fetchone()[0])
        self.call(self.admin,"settle")
        self.assertEqual(settle(self.store),0)
        self.call(self.hero,"offer",409,target="Blue",want="base-001",ids=ids[:1])
        self.call(self.admin,"visibility",mode="positions")
        self.assertEqual(self.call(self.hero)["standings"][1],dict(team="Blue",mine=False,position=2))
        self.call(self.admin,"visibility",mode="full")
        board = self.client.get("hiscores",headers=self.hero).raise_for_status().json()
        self.assertEqual(board["teams"][1]["total"],0)
        self.assertNotIn("slots",board["teams"][1])
        self.call(self.admin,"visibility",mode="full",breakdown=True)
        self.assertIn("slots", self.call(self.hero)["standings"][1])
        self.assertEqual(len(self.call(self.admin,"visibility",mode="hidden")["changes"]),4)
        self.clock.return_value = "2090-01-07T00:00:00Z"
        self.round = 3
        self.call(self.hero,"submit",409,ids=ids)
        self.call(self.hero,"offer",409,target="Blue",want="base-001",ids=ids[-1:])
        self.assertEqual(self.call(self.hero,"submit",ids=ids[:4]+extra[1:2])["hand"]["value"],8)
        self.reverse(pack)
        state = self.call(self.hero)
        self.assertIsNone(state["hand"])
        self.assertEqual(state["history"][0]["points"],0)
        verify(self.path)

    def test_exhaustion_follows_settled_copies_only(self):
        _, ids = self.award(four(0))
        _, extra = self.award([JOKERS[0], *four(0)[:2]])
        played = ids + extra[:1]
        self.call(self.hero, "submit", ids=played)
        self.call(self.hero, "withdraw")
        draft = self.call(self.hero, "submit", ids=played)
        self.assertFalse(any(c["exhausted"] for c in draft["cards"]))
        self.clock.return_value = "2090-01-04T00:00:00Z"
        self.assertEqual({c["id"] for c in self.call(self.hero)["cards"] if c["exhausted"]}, set(played))
        self.call(self.admin, "settle")
        self.clock.return_value = "2090-01-13T00:00:00Z"
        self.round = 5
        _, fresh = self.award(four(0)[2:] + [JOKERS[0]])
        state = self.call(self.hero)
        spent = [c for c in state["cards"] if c["exhausted"]]
        self.assertEqual({c["id"] for c in spent}, set(played))
        self.assertTrue(all(not c["forgeable"] for c in spent))
        self.assertEqual(state["standings"][1]["total"], 31)
        self.call(self.hero, "offer", 409, target="Blue", want="base-001", ids=ids[:1])
        self.call(self.hero, "submit", 409, ids=ids[:1]+extra[2:]+fresh)
        self.call(self.hero, "submit", ids=extra[1:]+fresh)
        verify(self.path)

    def test_refund_overflow_first_spend_and_expiry(self):
        pack, red = self.award(["base-001"]*3)
        _, blue = self.award(["base-002"]*3,"Lead")
        for a,b in zip(red,blue):
            o = self.call(self.hero,"offer",ids=[a],target="Blue",want="base-002")["offers"][-1]
            self.call(self.admin,"accept",offer=o["id"],ids=[b])
        self.clock.return_value = "2090-01-06T00:00:00Z"
        self.round = 2
        self.reverse(pack)
        self.assertEqual(self.call(self.hero)["tokens"],15)
        self.assertEqual(self.call(self.admin)["tokens"],15)
        _, more = self.award(["base-001"]*3)
        o = self.call(self.hero,"offer",ids=more[:1],target="Blue",want="base-002")["offers"][-1]
        wallet = self.call(self.admin,"accept",offer=o["id"],ids=blue[:1])["wallet"]
        self.assertEqual((wallet["ordinary"],len(wallet["expires"])),(12,2))
        self.clock.return_value = "2090-01-08T23:59:59Z"
        self.assertEqual(self.call(self.hero)["tokens"],14)
        self.clock.return_value = "2090-01-09T00:00:00Z"
        self.assertEqual(self.call(self.hero)["tokens"],12)
        verify(self.path)

    def test_trade_time_atomicity(self):
        _, red = self.award(["base-001"]*4)
        _, blue = self.award(["base-002"]*4,"Lead")
        offers = [self.call(self.hero,"offer",ids=[a],target="Blue",want="base-002")["offers"][-1]["id"]
                  for a in red]
        self.assertEqual(self.call(self.hero)["tokens"],3)
        def accept(i):
            return self.client.post("league",headers=self.admin,json=dict(
                action="accept",round=1,offer=offers[i],ids=[blue[i]])).status_code
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(accept,range(4)))
        self.assertEqual(sorted(codes), [200,200,200,409])
        self.assertEqual(self.call(self.hero)["tokens"],0)
        self.clock.return_value = "2090-01-02T00:00:00Z"
        self.assertEqual(accept(codes.index(409)),200)
        self.assertEqual(self.call(self.admin)["tokens"],2)

    def test_forge_protection_and_short_last_round(self):
        _, ids = self.award(["base-001"]*3)
        args = dict(ids=ids,inventory="team",recipe="targeted")
        self.call(self.hero,"reforge",409,**args)
        self.call(self.hero,"reforge",allowLast=True,**args)
        self.clock.return_value = "2090-01-13T00:00:00Z"
        self.round = 5
        _, natural = self.award(four(4))
        _, joker = self.award(JOKERS[:3])
        state = self.call(self.hero,"submit",ids=natural+joker[:1])
        self.assertEqual(state["deadline"],self.event["end"])
        self.clock.return_value = self.event["end"]
        self.assertEqual(settle(self.store),1)
        self.assertEqual(self.call(self.admin,"visibility",mode="full")["history"][0]["points"],30)
