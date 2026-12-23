from collections import Counter
from random import Random
from unittest import TestCase

from backend.bingo_balance import CREDITS, WEIGHTS, expectation, forge, sample, sensitivity, swap, volumes, windows
from backend.economy import encounter_reward, encounter_rules


class BingoBalance(TestCase):
    def test_scenarios_and_targets(self):
        rules = encounter_rules()
        self.assertEqual(volumes(None), CREDITS)
        self.assertEqual(len(volumes(100,15)),15)
        self.assertEqual(sum(windows(631)),631)
        self.assertTrue(WEIGHTS.keys() <= rules["bosses"].keys())
        self.assertTrue(all(sum(row)==10000 for row in rules["materials"].values()))
        self.assertTrue(all(sum(row)==10000 for row in encounter_rules(baseline=True)["materials"].values()))
        *_,dragon,joker = expectation(rules,volumes())
        self.assertTrue(.10 <= dragon <= .25)
        self.assertAlmostEqual(joker,.50,delta=.01)
        odds = sensitivity(rules)
        self.assertAlmostEqual(odds["joker_odds_100"],rules["jokerChance"],delta=.00005)
        self.assertGreater(odds["joker_odds_50"], odds["joker_odds_100"])

    def test_live_draw_matches_analytic_model(self):
        rules = encounter_rules()
        totals = volumes(50)
        results = sample(rules,totals,8)
        *_,dragon,joker = expectation(rules,totals)
        self.assertAlmostEqual(results["tier4"],dragon,delta=.025)
        self.assertAlmostEqual(results["joker"],joker,delta=.15)
        self.assertLessEqual(results["open_swap_trades"],28)

    def test_existing_rules_keep_guaranteed_second_card(self):
        rng = Random(87)
        old, new = encounter_rules(baseline=True), encounter_rules()
        self.assertNotEqual(old["version"],new["version"])
        for table,expected in [(old,{2}), (new,{1,2})]:
            lengths = {len(encounter_reward(rng,table,"solak",0)) for _ in range(100)}
            self.assertEqual(lengths,expected)

    def test_surplus_is_never_reforged_twice_or_spent_twice(self):
        stock = Counter({"base-001":31})
        self.assertEqual(forge(stock,Random(1)),0)
        self.assertEqual(stock,{"base-001":1,"base-053":10})
        other = Counter({"base-209":2})
        self.assertEqual(swap([stock,other],Random(1),True),[0,0])
        self.assertEqual(swap([stock,other],Random(1)),[1,1])
        self.assertEqual(stock["base-209"],1)
        self.assertEqual(other["base-209"],1)
