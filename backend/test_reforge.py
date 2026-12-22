from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
import sqlite3

from backend import test_league
from backend.collection import Collection
from backend.competition import plan, unwind
from backend.local import FIXTURE
from backend.recovery import verify
from backend.reforge import upgrade


class ReforgeTests(TestCase):
    setUp = test_league.League.setUp
    call = test_league.League.call
    award = test_league.League.award

    def copies(self, designs, player="a"):
        with self.store.connect() as db:
            n = db.execute("SELECT count(*) FROM packs").fetchone()[0]
        drop = dict(FIXTURE["drop"], characterId="character-"+player, sourceId=str(n),
                    occurredAt="2026-01-01T00:01:00Z", receivedAt="2026-01-01T00:02:00Z")
        with patch("backend.league.reward", return_value=designs):
            pack = self.store.accept(drop, evidence="fixture", rule="standard-v1", encounter_id="amascut")
        return [c["id"] for c in self.store.open_pack("player-"+player, pack["id"])["copies"]]

    def test_all_tiers_and_recipes(self):
        for slot in range(1, 209):
            self.assertEqual(upgrade([f"base-{slot:03}"]*3, "targeted"), f"base-{slot+52:03}")
        for invalid in ("base-209", "base-261"):
            with self.assertRaises(ValueError):
                upgrade([invalid]*3, "targeted")
        with self.assertRaises(ValueError):
            upgrade(["base-001"]*4+["base-053"], "random")

    def test_owner_can_forge_without_role_and_restart(self):
        self.call("a", "role", player="player-b", grant=False)
        ids = self.copies(["base-005"]*3, "b")
        self.call("a", "reforge", 422, ids=ids, recipe="targeted")
        state = self.call("b", "reforge", ids=ids, recipe="targeted")
        self.assertEqual(state["receipt"]["design"], "base-057")
        owner = Collection(self.path).binder("player-b")["copies"]
        self.assertFalse(set(ids).intersection(c["id"] for c in owner))
        self.assertEqual(owner[-1]["reforged"], "targeted")
        self.call("b", "reforge", 422, ids=ids, recipe="targeted")
        self.assertEqual(verify(self.path)["copies"], 11)

    def test_random_and_invalid_inputs(self):
        ids = self.copies([f"base-{i:03}" for i in range(1,6)])
        for bad in (ids[:3], [ids[0]]*3, [ids[0], ids[1], self.y], ids[:2]):
            self.call("a", "reforge", 422, ids=bad, recipe="targeted")
        out = self.call("a", "reforge", ids=ids, recipe="random")["receipt"]
        self.assertIn(int(out["design"][-3:]), range(53,105))
        self.assertEqual(verify(self.path)["copies"], 11)

    def test_reserved_cooling_and_closed(self):
        ids = self.copies(["base-005"]*3)
        args = dict(ids=ids, recipe="targeted")
        offer = self.call("a","offer",target="b",ids=ids[:1],want="base-008")["offers"][0]
        self.call("a","reforge",422,**args)
        self.call("a","cancel",offer=offer["id"])
        self.call("a","submit",ids=ids[:1])
        self.call("a","reforge",422,**args)
        self.clock.return_value = "2026-01-04T00:00:00Z"
        self.call("a","reforge",422,round=2,**args)
        self.clock.return_value = "2026-01-15T00:00:00Z"
        self.call("a","reforge",409,round=5,**args)

    def test_upgrade_follows_trade_and_source_reversal(self):
        ids = [self.copies(["base-005"])[0] for _ in range(3)]
        uid = self.call("a", "reforge", ids=ids, recipe="targeted")["receipt"]["id"]
        want = next(c["design"] for c in self.call("b")["cards"] if c["id"] == self.y)
        out = self.call("a","offer",target="b",ids=[uid],want=want)
        self.call("b","accept",ids=[self.y],offer=out["offers"][0]["id"])
        state = self.call("b", "submit", ids=[uid])
        self.assertEqual(state["hand"]["designs"], ["base-057"])
        self.call("b", "withdraw")
        extras = self.copies(["base-057"]*4, "b")
        self.call("b", "reforge", 422, ids=[uid,*extras[:2]], recipe="targeted")
        self.call("b", "reforge", 422, ids=[uid,*extras], recipe="random")
        with self.store.connect(write=True) as db:
            pack = db.execute("SELECT packId FROM card_copies WHERE copy_id=?", (ids[0],)).fetchone()[0]
            db.execute("INSERT INTO award_reversals VALUES(?,'player-a','test-team','now','invalid')", (pack,))
            unwind(db, plan(db, [ids[0]]), pack=pack)
        self.assertFalse(any(c["id"] == uid for c in self.call("b")["cards"]))
        self.assertTrue(set(ids[1:]) <= {c["id"] for c in self.call("a")["cards"]})
        self.assertIn(self.y, {c["id"] for c in self.call("b")["cards"]})
        verify(self.path)

    def test_race_and_atomic_failure(self):
        ids = self.copies(["base-160"]*3)
        body = dict(action="reforge", round=1, ids=ids, recipe="targeted")

        def submit(_):
            return self.client.post("/api/v1/league", json=body,
                headers={"Authorization":"Bearer a","X-PvM-Event":"e"}).status_code

        with self.store.connect(write=True) as db:
            db.execute("""CREATE TRIGGER fail BEFORE INSERT ON forge_inputs
                          BEGIN SELECT RAISE(ABORT,'fail'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            submit(None)
        with self.store.connect(write=True) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM reforges").fetchone()[0], 0)
            db.execute("DROP TRIGGER fail")
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(submit, range(2))), [200,422])
        self.assertEqual(verify(self.path)["copies"], 11)

    def test_simulation_excludes_upgrades_and_separates_players(self):
        from collections import Counter
        from backend.simulate_league import surplus
        stock = dict.fromkeys(range(10), "base-001")
        owners = {i: i//5 for i in stock}
        groups = list(surplus(stock, owners, Counter({0:1}), 1, {1, 5}))
        self.assertEqual(len(groups), 1)
        recipe, ids = groups[0]
        self.assertEqual(recipe, "targeted")
        self.assertEqual(set(ids), {6,7,8})
