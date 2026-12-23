"""Reproduce the two-week bingo sensitivity study. No player data or live DB."""
import argparse
from collections import Counter
import json
from itertools import combinations
from math import prod
from random import Random
from statistics import mean, quantiles

from backend.economy import FACES, SET, STANDARD, encounter_reward, encounter_rules, spotlight
from backend.reforge import RECIPES, upgrade

CREDITS = (155,147,148,192,179,194,194,166,73,137,167,157,195)
TILES = (21,16,16,29,20,29,30,24,4,17,22,22,30)
# Approximate weights from the visible Team 4 requirements. Split dungeon
# groups across their bosses. Omit unsupported Legiones and the harpoon and bow tile.
WEIGHTS = {
    "amascut":1, "arch-glacor":6, "barrows":11, "ghrazi-blood-knights":3,
    "sanctum-guardian":1, "masuta":1, "seiryu":1,
    "general-graardor":7, "commander-zilyana":7, "kree-arra":7, "k-ril-tsutsaroth":7,
    "rise-of-the-six":8, "telos":4, "rasial":7, "zamorak":6,
    "vindicta":4, "gregorovic":4, "helwyr":5, "twin-furies":4,
    "kerapac":5, "nex-angel-of-death":6, "nex":9, "black-stone-dragon":3,
    "the-ambassador":3, "tzkal-zuk":5, "vorkath":3, "croesus":9,
    "vorago":4, "queen-black-dragon":3, "beastmaster-durzag":6,
    "yakamaru":4, "solak":8,
}
DAYS = 14
SUITS = SET["suits"]
SLOTS = len(STANDARD)//5


def volumes(daily=100, teams=13):
    if teams not in (13,15) or (daily is not None and daily <= 0):
        raise ValueError("Choose 13 or 15 teams and positive daily volume")
    weights = CREDITS + ((166,166) if teams==15 else ())
    if daily is None:
        return weights
    return [round(DAYS*daily*w/mean(weights)) for w in weights]


def mix(rules, day, focus=1, high=1):
    active = spotlight(rules, day)
    return {boss:w * (focus if boss in active else 1)
            * (high if rules["bosses"][boss]["material"]=="high" else 1)
            for boss,w in WEIGHTS.items()}


def windows(total):
    return [round(total*(i+1)/DAYS)-round(total*i/DAYS) for i in range(DAYS)]


def expectation(rules, totals, focus=1, high=1):
    """Exact no-hit probability per rank/suit, including multi-card packs."""
    daily = []
    for day in range(DAYS):
        weights = mix(rules,day,focus,high)
        mass = sum(weights.values())
        hit = Counter()
        for boss, w in weights.items():
            pool = rules["bosses"][boss]
            ranks = pool["ranks"]
            tier = "spotlight" if boss in spotlight(rules,day) else pool["material"]
            odds = rules["materials"][tier]
            for t, weight in enumerate(odds):
                p = weight / sum(odds) / len(ranks) / len(SUITS)
                miss = (1-p)**pool.get("count",1) * (1-p*pool.get("bonusChance",0))
                for rank in ranks:
                    hit[t,rank] += w/mass*(1-miss)
            if boss in rules["jokerBosses"]:
                hit["joker"] += w/mass*rules["jokerChance"]
        daily.append(hit)
    def team(total):
        draws = windows(total)
        def chance(key):
            return 1-prod((1-h[key])**n for h,n in zip(daily,draws))
        return [mean(chance((t,r)) for r in range(2,15)) for t in range(5)]+[chance("joker")]
    return [mean(col) for col in zip(*(team(n) for n in totals))]


def forge(stock, rng):
    """Use natural surplus only. Protect a slot before trying either recipe."""
    output = Counter()
    for tier in range(4):
        mixed = []
        for d,n in list(stock.items()):
            if FACES[d][2] != tier:
                continue
            sets, spare = divmod(n-1, RECIPES["targeted"])
            if sets:
                output[upgrade([d]*RECIPES["targeted"],"targeted")] += sets
                stock[d] -= sets*RECIPES["targeted"]
            mixed.extend([d]*spare)
        rng.shuffle(mixed)
        while len(mixed) >= RECIPES["random"]:
            inputs = [mixed.pop() for _ in range(RECIPES["random"])]
            output[upgrade(inputs, "random", rng.choice)] += 1
            stock.subtract(inputs)
    stock.update(output)
    return sum(n for d,n in output.items() if FACES[d][2]==4)


def swap(stocks, rng, dragon_only=False):
    """Late matching market. Both sides retain one and gain a missing design."""
    remaining = [28]*len(stocks)
    pairs = list(combinations(range(len(stocks)),2))
    def spare(i,j):
        return next((d for d in order[i] if stocks[i][d]>1 and not stocks[j][d]),None)
    order = [sorted((d for d,n in s.items() if n>1 and FACES[d][2]<=4
                     and (not dragon_only or FACES[d][2]==4)),key=lambda d:-FACES[d][2])
             for s in stocks]
    for _ in range(28):
        rng.shuffle(pairs)
        matches = 0
        for a,b in pairs:
            if min(remaining[a],remaining[b])<1:
                continue
            x,y = spare(a,b),spare(b,a)
            if x and y:
                for i,j,d in ((a,b,x),(b,a,y)):
                    stocks[i][d] -= 1
                    stocks[j][d] += 1
                    remaining[i] -= 1
                matches += 1
        if not matches:
            break
    return [28-n for n in remaining]


def filled(stock, tier):
    return sum(FACES[d][2]==tier for d in stock)


def sample(rules, totals, runs, seed=329, focus=1, high=1):
    """Use the production draw for each pack. Branch at close for policy comparisons."""
    rng = Random(seed)
    market = Random(seed+1)
    weights = [mix(rules,i,focus,high) for i in range(DAYS)]
    data = Counter()
    fills = []
    for _ in range(runs):
        stocks = []
        unique = []
        for i,total in enumerate(totals):
            stock = Counter()
            stocks.append(stock)
            for day,n in enumerate(windows(total)):
                w = weights[day]
                for boss in rng.choices(list(w),list(w.values()),k=n):
                    cards = encounter_reward(rng,rules,boss,day)
                    if day>=9:
                        data["late_new"] += any(d not in stock for d in cards)
                        data["late"] += 1
                    stock.update(cards)
            d = filled(stock,4)
            unique.append(sum(FACES[k][2]<5 for k in stock))
            fills.append(d)
            for tier in range(5):
                data["tier"+str(tier)] += filled(stock,tier)/SLOTS
            data["zero"] += d==0
            for floor in range(5):
                data["royal"+str(floor)] += any(
                    all(any(STANDARD[r,s,t] in stock for t in range(floor,5)) for r in range(10,15))
                    for s in SUITS)
            data["in_range"] += 6<=d<=13
            data["joker"] += filled(stock,5)>0
            data["dragon_copies"] += sum(n for k,n in stock.items() if FACES[k][2]==4)
            data["rune_copies"] += sum(n for k,n in stock.items() if FACES[k][2]==3)
            data["cards"] += stock.total()
            if totals[i]>=sorted(totals)[-4]:
                data["leaders"] += d
                data["leader_count"] += 1
        ordered = sorted(unique, reverse=True)
        data["first_fourth"] += (ordered[0]-ordered[3])*len(totals)
        for label,only in (("dragon_swap",True),("open_swap",False)):
            traded = [s.copy() for s in stocks]
            data[label+"_trades"] += sum(swap(traded,market,only))
            data[label] += sum(filled(s,4) for s in traded)
        for s in stocks:
            data["forged"] += forge(s,market)
            data["after_forge"] += filled(s,4)
        swap(stocks,market)
        data["both"] += sum(filled(s,4) for s in stocks)
    count = len(fills)
    q = quantiles(fills,n=10,method="inclusive")
    return dict(n=count,p10=q[0],p90=q[-1],natural=mean(fills),top=data["leaders"]/data["leader_count"],
                late_new=data["late_new"]/data["late"],
                **{k:v/count for k,v in data.items() if k not in ("late","late_new","leaders","leader_count")})


def study(runs=250,seed=329):
    old,new = encounter_rules(baseline=True),encounter_rules()
    totals = volumes()
    scenarios = {"v1":(old,totals), "v2":(new,totals), "15 teams":(new,volumes(100,15)),
                 "50/day":(new,volumes(50)), "150/day":(new,volumes(150))}
    report = {"seed":seed, "daily_mean":100, "events":runs, "volumes":totals}
    for label,(table,counts) in scenarios.items():
        report[label] = dict(expected=expectation(table,counts),
                             simulated=sample(table,counts,runs,seed))
    for label,n,focus,high in [("credits",None,1,1), ("75/day",75,1,1), ("125/day",125,1,1),
                               ("more spotlight",100,2,1), ("no spotlight",100,0,1),
                               ("less high",100,1,.5), ("more high",100,1,2)]:
        report[label] = expectation(new,volumes(n),focus,high)
    report.update(sensitivity(new))
    return report


def sensitivity(rules):
    """Stress the assumptions about group access and unobserved repeats."""
    profiles = [expectation(rules,[n],high=tiles/mean(TILES))
                for n,tiles in zip(volumes(),TILES)]
    data = {"tile_access":[mean(column) for column in zip(*profiles)]}
    for n in (min(volumes()),max(volumes())):
        data[f"{n} packs"] = expectation(rules,[n])
    # Solve for 50% average ownership, averaging teams rather than packs.
    eligible = sum(WEIGHTS[b] for b in rules["jokerBosses"])/sum(WEIGHTS.values())
    for rate in (None,50,75,100,125,150):
        totals = volumes(rate)
        lo,hi = 0,1
        for _ in range(32):
            mid = (lo+hi)/2
            if mean((1-eligible*mid)**n for n in totals) > .5:
                lo = mid
            else:
                hi = mid
        data[f"joker_odds_{rate or 'credits'}"] = (lo+hi)/2
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs",type=int,default=250)
    cli.add_argument("--seed",type=int,default=329)
    args = cli.parse_args()
    if args.runs<1:
        cli.error("Use at least one event")
    print(json.dumps(study(args.runs,args.seed),indent=2))
