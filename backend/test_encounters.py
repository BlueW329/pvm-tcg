from random import Random
from unittest import TestCase
from unittest.mock import patch

from backend.economy import FACES, JOKERS, SET, STANDARD, encounter_reward, encounter_rules, spotlight
from backend.simulate_league import simulate


class EncounterRules(TestCase):
    def test_coverage_and_no_rank_leaks(self):
        rules = encounter_rules()
        rng = Random(87)
        reachable = set()
        for boss, pool in rules["bosses"].items():
            for rank in pool["ranks"]:
                for suit in SET["suits"]:
                    for tier, weight in enumerate(rules["materials"][pool["material"]]):
                        if weight:
                            reachable.add(STANDARD[rank, suit, tier])
            for day in range(60):
                hand = encounter_reward(rng, rules, boss, day)
                self.assertGreaterEqual(len(hand), pool.get("count", 1))
                for card in hand:
                    if card in JOKERS:
                        self.assertIn(boss, rules["jokerBosses"])
                    else:
                        self.assertIn(FACES[card][0], pool["ranks"])
        self.assertEqual(reachable, set(STANDARD.values()))
        self.assertEqual(len(reachable), 260)
        self.assertEqual(len(JOKERS), 20)
        self.assertEqual(set(rules["bosses"]["croesus"]["ranks"]), set(range(2, 15)))

    def test_bonus_and_spotlight_boundaries(self):
        rules = encounter_rules()
        rules["jokerChance"] = 1
        rules["bosses"]["croesus"]["bonusChance"] = 1
        rules["materials"]["spotlight"] = [0,0,0,0,1]
        rules["materials"]["high"] = [1,0,0,0,0]
        self.assertEqual(spotlight(rules, 3), spotlight(rules, 0))
        rng = Random(90)
        for day in range(4):
            for boss in ("amascut","nex-angel-of-death","beastmaster-durzag","yakamaru","zamorak"):
                draw = encounter_reward(rng, rules, boss, day)
                self.assertEqual(sum(d in JOKERS for d in draw), int(boss in rules["jokerBosses"]))
                self.assertEqual({FACES[d][2] for d in draw if d not in JOKERS},
                                 {4 if boss in spotlight(rules, day) else 0})
            self.assertEqual(len(encounter_reward(rng, rules, "croesus", day)), 2)

    def test_simulator_uses_same_draw_and_short_round(self):
        with patch("backend.simulate_league.encounter_reward", wraps=encounter_reward) as draw:
            result = simulate(paired=True, days=14, teams=1, packs=2, spread=0,
                              preferences={"nex-angel-of-death":1})
        self.assertEqual(result["perEvent"]["packs"], 28)
        self.assertEqual([call.args[-1] for call in draw.call_args_list], [d for d in range(14) for _ in range(2)])
