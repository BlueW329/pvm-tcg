"""Executable two-pack examples for the future persistence adapter."""
from datetime import datetime
import json
from pathlib import Path
import unittest

from backend.catalogue import BASE
from backend.league_awards import Assignment, Award

example = json.loads((Path(__file__).parents[1] / "tests/fixtures/league-awards.json").read_text())
stamp = datetime.fromisoformat


def approved(key, at, order):
    event = example["event"]
    drop = example["drops"][key]
    return Award(event["id"], event["rule"], example["source"], key, example["player"],
                 stamp(drop["earned"]), at, order, drop["personal"], drop["team"], tuple(drop["designs"]))


class LeagueAwardRules(unittest.TestCase):
    def test_synthetic_timeline(self):
        catalogue = json.loads(BASE.read_text())["designs"]
        roster, awards = [], {}
        packs = set()
        for order, step in enumerate(example["steps"]):
            at = stamp(step["at"])
            with self.subTest(step=order, at=at):
                if "assign" in step:
                    roster.append(Assignment(step["assign"], at, order))
                elif "approve" in step:
                    key = step["approve"]
                    if key not in awards:
                        award = awards[key] = approved(key, at, order)
                        self.assertTrue(set(award.designs) <= catalogue.keys())
                        self.assertTrue(stamp(example["event"]["start"]) <= award.earned < stamp(example["event"]["end"]))
                        for pack in (award.personal_pack, award.team_pack):
                            self.assertNotIn(pack, packs)
                            packs.add(pack)
                            self.assertEqual(tuple(d for _, d in award.copies(pack)), award.designs)
                elif "open" in step:
                    award = next(a for a in awards.values() if a.personal_pack == step["open"])
                    awards[award.drop_id] = award.open_personal(example["player"], at)
                else:
                    key = step["reverse"]
                    awards[key] = awards[key].reverse(at)

                pending, personal = [], []
                teams = {team: [] for team in example["teams"]}
                for award in awards.values():
                    if not award.opened and not award.reversed_at:
                        pending.append(award.personal_pack)
                    owned, destination, credit = award.holdings(roster)
                    personal.extend(uid for uid, _ in owned)
                    if destination:
                        teams[destination].extend(uid for uid, _ in credit)
                self.assertEqual([pending, personal, *teams.values()], step["expect"])

    def test_independent_open_and_reversal(self):
        now = stamp("2090-01-02T10:00:00Z")
        roster = [Assignment("Red", now, 1)]
        award = approved("d1", now, 2)
        with self.assertRaises(PermissionError):
            award.open_personal("captain", now)
        opened = award.open_personal(award.player, now)
        self.assertIs(opened.open_personal(award.player, now), opened)
        personal, team, competitive = opened.holdings(roster)
        self.assertEqual(award.holdings(roster), ((), team, competitive))
        self.assertEqual(team, "Red")
        self.assertTrue(set(personal).isdisjoint(competitive))
        revoked = opened.reverse(now)
        self.assertEqual(revoked.holdings(roster), ((), None, ()))
        self.assertIs(revoked.reverse(now), revoked)
        with self.assertRaises(ValueError):
            revoked.open_personal(award.player, now)

    def test_same_second_transfer_uses_server_order(self):
        now = stamp(example["drops"]["d4"]["earned"])
        roster = [Assignment("Red", now, 1), Assignment("Blue", now, 3)]
        self.assertIsNone(approved("d4", now, 2).team_destination(roster))
        self.assertEqual(approved("d4", now, 4).team_destination(roster), "Blue")
