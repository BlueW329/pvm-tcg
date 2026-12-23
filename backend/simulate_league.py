"""Seeded experiment. Sample legal strategies, never claim optimal play."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import correlation, mean, StatisticsError

from backend import discovery, scoring
from backend.economy import encounter_rules, encounter_reward
from backend.reforge import RECIPES, upgrade
from backend.economy import DEFAULTS, FACES, SET, TIERS, evaluate, placements, reward, validate


def choose(rng, stock, previous, rules, aggressive, samples, *, scored=False):
    # Stock maps permanent copy numbers to designs. Test natural straight flushes
    # and targeted sets as well as random five-card draws.
    faces = defaultdict(list)
    for uid, design in stock.items():
        rank, suit, tier = FACES[design]
        faces[rank, suit].append(uid)
    for group in faces.values():
        group.sort(key=lambda i: FACES[stock[i]][2])
    ids = list(stock)
    if not ids:
        return None

    def trials():
        if scored:
            joker = next((uid for uid in ids if FACES[stock[uid]][2] == 5), None)
            for rank in range(2, 15):
                suits = [faces[rank, suit] for suit in SET["suits"]]
                if all(suits):
                    four = [group[-1] for group in suits]
                    if joker is not None:
                        yield four+[joker]
                    kicker = next((i for i in ids if FACES[stock[i]][0] not in (0, rank)), None)
                    if kicker is not None:
                        yield four+[kicker]
        for suit in SET["suits"]:
            for high in range(14, 4, -1):
                line = [faces[rank if rank > 1 else 14, suit] for rank in range(high, high-5, -1)]
                if all(line):
                    yield [g[0] for g in line]
                    yield [g[-1] for g in line]
                    if previous and previous["score"] == [9, 14]:
                        # Try a one-step material upgrade for each position.
                        promoted = [next((i for i in g if FACES[stock[i]][2] > t), None)
                                    for g, t in zip(line, previous["tiers"])]
                        if None not in promoted:
                            yield promoted
        for rank in range(2, 15):
            group = [faces[rank, s][0] for s in SET["suits"] if faces[rank, s]]
            if group:
                yield group
                yield group[:1]
        for _ in range(samples):
            yield rng.sample(ids, min(5, len(ids)))

    valid = []
    for selection in trials():
        try:
            designs = [stock[i] for i in selection]
            result = scoring.hand(designs) if scored else evaluate(designs, previous, rules)
        except ValueError:
            continue
        valid.append((result, selection))
    if not valid:
        return None
    if scored:
        return max(valid, key=lambda pair: pair[0]["value"])
    valid.sort(key=lambda pair: (pair[0]["score"], [-t for t in pair[0]["tiers"]]))
    return valid[-1 if aggressive else len(valid)//2]


def surplus(stock, owners, cooling, round_no, forged):
    """Keep one of each design per player. Use matching triples before mixed fives."""
    groups = defaultdict(list)
    for uid, design in stock.items():
        if uid not in forged and cooling[uid] < round_no and FACES[design][2] < 4:
            groups[owners[uid], design].append(uid)
    mixed = defaultdict(list)
    for (owner, design), ids in groups.items():
        ids.pop()
        while len(ids) >= RECIPES["targeted"]:
            yield "targeted", [ids.pop() for _ in range(RECIPES["targeted"])]
        mixed[owner, FACES[design][2]].extend(ids)
    for ids in mixed.values():
        while len(ids) >= RECIPES["random"]:
            yield "random", [ids.pop() for _ in range(RECIPES["random"])]


def simulate(seed=1, runs=1, teams=15, days=14, packs=100, size=7, spread=.25,
             samples=30, strategy="mixed", rules=DEFAULTS, preferences=None, trading=True, reforge=False, paired=False, discovery_mode=False):
    validate(rules)
    if min(runs, teams, days, packs, size, samples) < 1 or not 0 <= spread <= 1:
        raise ValueError("Check positive counts and activity spread in [0,1]")
    if discovery_mode:
        paired = True
        table = discovery.initial()
    else:
        table = encounter_rules() if paired else rules
    prefs = preferences or dict.fromkeys(table["bosses"], 1)
    if not prefs.keys() <= table["bosses"].keys() or min(prefs.values()) < 0 or not sum(prefs.values()):
        raise ValueError("Invalid boss weights")
    rng = Random(seed)
    forge_rng = Random(seed + 1)
    totals, tiers, missing = Counter(), Counter(), Counter()
    scores, rounds = defaultdict(list), defaultdict(list)
    activity, results = [], []
    hours = 72 if discovery_mode else rules["hours"]
    n = ceil(days * 24 / hours)
    for _ in range(runs):
        stock = [{} for _ in range(teams)]
        counts = [Counter() for _ in stock]
        natural = [set() for _ in stock]
        personal, ordinals = defaultdict(set), Counter()
        previous = [None] * teams
        tokens, points, cooling = Counter(), Counter(), Counter()
        rates = [packs * mean(rng.uniform(1-spread, 1+spread) for _ in range(size)) for _ in stock]
        modes = ["best sampled" if discovery_mode else strategy if strategy != "mixed" else ("aggressive" if t%2 else "conservative")
                 for t in range(teams)]
        issued = set()
        owners, forged = {}, set()
        uid = 0
        for r in range(1, n+1):
            elapsed = min(days*24, r*hours)
            for t, rate in enumerate(rates):
                amount = round(rate * elapsed/24) - round(rate * (r-1)*hours/24)
                days_added = ceil(elapsed/24)-ceil((r-1)*hours/24)
                if discovery_mode:
                    tokens[t] = min(12, tokens[t]+3*days_added)
                else:
                    tokens[t] += days_added*rules["tokens"]
                totals["packs"] += amount
                bosses = rng.choices(list(prefs), list(prefs.values()), k=amount)
                for index, boss in enumerate(bosses):
                    owner = (0 if paired else forge_rng.randrange(size)) if reforge else None
                    if paired:
                        # Spread drops over the actual round, including a short final round.
                        start = (r - 1) * hours
                        day = int((start + (index + 0.5) * (elapsed - start) / amount) // 24)
                        if discovery_mode:
                            member = (t, rng.randrange(size))
                            ordinals[member, boss] += 1
                            pool = table["bosses"][boss]
                            progress = (discovery.completion(personal[member], natural[t], pool["ranks"])
                                        if pool["overflow"] else [])
                            draw, _ = discovery.reward(rng, table, boss, day, ordinals[member, boss], progress)
                            personal[member].update(draw)
                            natural[t].update(draw)
                        else:
                            draw = encounter_reward(rng, table, boss, day)
                    else:
                        draw = reward(rng, rules["bosses"][boss])
                    for d in draw:
                        uid += 1
                        if reforge:
                            owners[uid] = owner
                        stock[t][uid] = d
                        counts[t][d] += 1
                        issued.add(d)
                        tiers[TIERS[FACES[d][2]]] += 1
            if trading:
                # Match mutually useful surplus designs, charging both teams.
                pairs = list(combinations(range(teams), 2))
                rng.shuffle(pairs)
                tradable = [defaultdict(set) for _ in stock]
                if discovery_mode:
                    for t, pool in enumerate(stock):
                        for uid_in_pool, d in pool.items():
                            if cooling[uid_in_pool] < r:
                                tradable[t][d].add(uid_in_pool)
                for a, b in pairs:
                    def spare(i, j):
                        return next((d for d, c in counts[i].items() if c > 1 and not counts[j][d]
                                     and (not discovery_mode or tradable[i][d])), None)
                    x, y = spare(a, b), spare(b, a)
                    if not x or not y:
                        continue
                    totals["mutualOpportunities"] += 1
                    if min(tokens[a], tokens[b]) < 1:
                        continue
                    exchanged = []
                    for i, j, design in [(a, b, x), (b, a, y)]:
                        if discovery_mode:
                            card = tradable[i][design].pop()
                            tradable[j][design].add(card)
                        else:
                            card = next(k for k, d in stock[i].items() if d == design)
                        exchanged.append(card)
                        stock[j][card] = stock[i].pop(card)
                        counts[i][design] -= 1
                        counts[j][design] += 1
                        tokens[i] -= 1
                    if reforge:
                        left, right = exchanged
                        owners[left], owners[right] = owners[right], owners[left]
                    totals["swaps"] += 1
            hands = {}
            for t in range(teams):
                if reforge:
                    for recipe, ids in surplus(stock[t], owners, cooling, r, forged):
                        designs = [stock[t].pop(i) for i in ids]
                        counts[t].subtract(designs)
                        output = upgrade(designs, recipe, forge_rng.choice)
                        uid += 1
                        owners[uid] = owners[ids[0]]
                        forged.add(uid)
                        stock[t][uid] = output
                        counts[t][output] += 1
                        totals[recipe] += 1
                pool = {i:d for i,d in stock[t].items() if cooling[i] < r}
                pick = choose(rng, pool, previous[t], rules, modes[t] == "aggressive", samples, scored=discovery_mode)
                if pick is None:
                    totals["noCandidate"] += 1
                    continue
                hand, used = pick
                previous[t] = hands[t] = hand
                rounds[r].append(hand["score"][0])
                for i in used:
                    if discovery_mode:
                        cooling[i] = n  # All settled copies are spent through the final round.
                    else:
                        cooling[i] = r + rules["cooldown"]
            if discovery_mode:
                points.update({t:h["value"] for t,h in hands.items()})
            else:
                points.update(placements(hands, teams, rules["points"]))
        if discovery_mode:
            for designs in natural:
                totals["dragonSlots"] += sum(FACES[d][2] == 4 for d in designs)
                totals["jokerTeams"] += any(FACES[d][2] == 5 for d in designs)
        missing.update(sorted(FACES.keys() - issued))
        for t, cards in enumerate(stock):
            unique = len(counts[t])
            totals["unique"] += unique
            totals["duplicates"] += len(cards) - unique
            score = points[t] + (scoring.binder(cards.values())["binder"] if discovery_mode
                                 else unique * rules["collectionPoints"])
            scores[modes[t]].append(score)
            results.append(score)
            activity.append(rates[t])
    try:
        association = correlation(activity, results)
    except StatisticsError:
        association = None
    metrics = {}
    if discovery_mode:
        metrics = dict(naturalDragonFill=totals["dragonSlots"]/(52*teams*runs),
                       naturalJokerShare=totals["jokerTeams"]/(teams*runs))
    return dict(**metrics, seed=seed, runs=runs, teams=teams, days=days, rounds=n,
                perEvent={k:totals[k]/runs for k in ("packs","mutualOpportunities","swaps","targeted","random")} |
                         {"cards":sum(tiers.values())/runs},
                materialsPerEvent={t:c/runs for t,c in tiers.items()}, eventsMissingDesign=dict(missing),
                meanCompletion=totals["unique"]/(len(FACES)*teams*runs),
                duplicatesPerTeam=totals["duplicates"]/(teams*runs),
                noCandidateRate=totals["noCandidate"]/(teams*n*runs),
                meanCategory={r:mean(v) for r,v in rounds.items()},
                scoreByStrategy={s:dict(low=min(v),mean=mean(v),high=max(v)) for s,v in scores.items()},
                activityScoreCorrelation=association)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key, default in dict(seed=1, runs=1, teams=15, days=14, packs=100, size=7, samples=30).items():
        cli.add_argument("--"+key, type=int, default=default)
    cli.add_argument("--spread", type=float, default=.25)
    cli.add_argument("--strategy", choices=["mixed","aggressive","conservative"], default="mixed")
    cli.add_argument("--discovery", dest="discovery_mode", action="store_true",
                     help="Use new paired-event settings with personal and team discovery progress")
    cli.add_argument("--paired", action="store_true", help="Use two-pack boss pools and spotlight windows")
    cli.add_argument("--reforge", action="store_true", help="Reforge spare copies per team in paired mode, per player otherwise")
    cli.add_argument("--no-trading", dest="trading", action="store_false")
    cli.add_argument("--rules", type=lambda p: json.loads(Path(p).read_text()), default=DEFAULTS)
    cli.add_argument("--preferences", type=json.loads)
    print(json.dumps(simulate(**vars(cli.parse_args())), indent=2))
