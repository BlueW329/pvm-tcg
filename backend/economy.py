"""Experimental event rules shared by the simulator and collection server."""
from collections import Counter
from itertools import combinations, product
import json
from pathlib import Path
from statistics import mean

from backend.catalogue import BASE

DEFAULTS = json.loads(Path(__file__).with_suffix(".json").read_text())
SET = json.loads(BASE.read_text())
TIERS = ["Bronze", "Steel", "Mithril", "Rune", "Dragon", "Prismatic"]
RANKS = {str(n): n for n in range(2, 11)} | dict(Jack=11, Queen=12, King=13, Ace=14)
FACES = {k: (RANKS.get(v["rank"], 0), v["suit"], TIERS.index(v["material"]))
         for k, v in SET["designs"].items()}
STANDARD = {face: key for key, face in FACES.items() if face[2] < 5}
JOKERS = [key for key, face in FACES.items() if face[2] == 5]
LABELS = ["High card", "Pair", "Two pair", "Three of a kind", "Straight",
          "Flush", "Full house", "Four of a kind", "Straight flush", "Royal flush"]
STAGE6_LABELS = LABELS + ["Five of a kind"]
STAGE6_BANDS = ((2, 25), (15, 45), (30, 55), (45, 75), (65, 100))
STAGE6_BINDER_WEIGHTS = (1, 2, 4, 6, 10)


def validate(cfg):
    def integer(x, low, high):
        return type(x) is int and low <= x <= high

    if not isinstance(cfg, dict) or cfg.keys() != DEFAULTS.keys():
        raise ValueError("Check rule fields")
    if not all(integer(cfg[k], int(k == "hours"), 720)
               for k in ("hours", "tokens", "cooldown", "points", "collectionPoints")):
        raise ValueError("Invalid timing, points or tokens")
    if any(type(cfg[k]) is not bool for k in ("onePerMaterial", "exact")):
        raise ValueError("Expected boolean options")
    if not isinstance(cfg["bosses"], dict) or not cfg["bosses"]:
        raise ValueError("Choose encounters")
    for boss, row in cfg["bosses"].items():
        if boss not in SET["encounters"] or not isinstance(row, list) or len(row) not in (5, 6):
            raise ValueError("Invalid encounter or reward fields")
        rank, count, floor, weights, chance = row[:5]
        multiplier = row[5] if len(row) == 6 else 1
        if not (integer(rank, 2, 14) and integer(count, 1, 25) and integer(floor, 0, 4)
                and integer(multiplier, 1, 10) and count * multiplier <= 25
                and isinstance(weights, list) and len(weights) == 5
                and all(integer(w, 0, 10000) for w in weights) and sum(weights[floor:])
                and type(chance) in (float, int) and 0 <= chance <= 1):
            raise ValueError(f"Check reward for {boss}")


def reward(rng, rule):
    rank, count, floor, weights, chance = rule[:5]
    # Scale the ordinary roll count. The Joker is always one roll per drop.
    if len(rule) == 6:
        count *= rule[5]
    tiers = rng.choices(range(floor, 5), weights[floor:], k=count)
    result = [STANDARD[rank if i == 0 else rng.randint(2, 14), rng.choice(SET["suits"]), tier]
              for i, tier in enumerate(tiers)]
    if rng.random() < chance:
        result.append(rng.choice(JOKERS))
    return result


def strength(faces):
    counts = Counter(r for r, s in faces)
    order = sorted(counts, key=lambda r: (counts[r], r), reverse=True)
    pattern = sorted(counts.values(), reverse=True)
    flush = len(faces) == 5 and len({s for r, s in faces}) == 1
    wheel = order == [14, 5, 4, 3, 2]
    if len(order) == 5 and (wheel or order[0] - order[-1] == 4):
        high = 5 if wheel else order[0]
        return [9 if flush and high == 14 else 8 if flush else 4, high]
    if flush:
        return [5, *order]
    category = {(4,): 7, (4, 1): 7, (3, 2): 6, (3,): 3, (3, 1): 3,
                (3, 1, 1): 3, (2, 2): 2, (2, 2, 1): 2}.get(tuple(pattern), int(pattern[0] == 2))
    return [category, *order]


def evaluate(designs, previous, cfg):
    if not 1 <= len(designs) <= 5:
        raise ValueError("Choose one to five cards")
    cards = [FACES[d] for d in designs]
    tiers = sorted(t for r, s, t in cards)
    if cfg["onePerMaterial"] and len(set(tiers)) != len(cards):
        raise ValueError("Choose one card per material")
    faces = [(r, s) for r, s, t in cards if t < 5]
    if len(set(faces)) != len(faces) or tiers.count(5) > 1:
        raise ValueError("Duplicate face or multiple Jokers")
    score = strength(faces) if 5 not in tiers else max(
        strength(faces + [wild]) for wild in product(range(2, 15), SET["suits"]) if wild not in faces)
    if previous:
        old = previous["score"]
        if (score < old if cfg["exact"] else score[0] < old[0]):
            raise ValueError("Below the team's permanent floor")
        if score == old and not all(t > u for t, u in zip(tiers, previous["tiers"], strict=True)):
            raise ValueError("A repeat requires every material to improve")
    return dict(score=score, label=LABELS[score[0]], tiers=tiers, designs=designs)


def placements(hands, teams, points):
    scores = [h["score"] for h in hands.values()]
    return {team: points * mean(range(teams - sum(s >= h["score"] for s in scores) + 1,
                                      teams - sum(s > h["score"] for s in scores) + 1))
            for team, h in hands.items()}


def binder_points(designs):
    """Tier-weighted Stage 6 binder completion score across distinct standard designs."""
    return sum(STAGE6_BINDER_WEIGHTS[FACES[d][2]]
               for d in set(designs) if d in FACES and FACES[d][2] < 5)


def band_score(band_tier, category):
    low, high = STAGE6_BANDS[band_tier]
    if category >= 10:
        return round(high + (high - low) * 0.3)
    return round(low + (high - low) * (category / 9))


def evaluate_stage6(designs):
    """Stage 6 banded poker evaluator: no permanent floor, lowest ordinary tier selects band."""
    if not 1 <= len(designs) <= 5:
        raise ValueError("Choose one to five cards")
    if any(d not in FACES for d in designs):
        raise ValueError("Unavailable or sealed card")
    cards = [FACES[d] for d in designs]
    tiers = sorted(t for _, _, t in cards)
    faces = [(r, s) for r, s, t in cards if t < 5]
    if len(set(faces)) != len(faces) or tiers.count(5) > 1:
        raise ValueError("Duplicate face or multiple Jokers")
    ordinary = [t for t in tiers if t < 5]
    if not ordinary:
        raise ValueError("Include at least one standard card with a Joker")
    band_tier = min(ordinary)
    if 5 not in tiers:
        score = strength(faces)
    else:
        score = max(strength(faces + [wild])
                    for wild in product(range(2, 15), SET["suits"]) if wild not in faces)
        if len(faces) == 4 and len({r for r, _ in faces}) == 1:
            score = max(score, [10, faces[0][0]])
    pts = band_score(band_tier, score[0])
    return dict(
        score=score,
        label=STAGE6_LABELS[score[0]],
        tiers=tiers,
        designs=designs,
        band=TIERS[band_tier],
        bandTier=band_tier,
        bandRange=list(STAGE6_BANDS[band_tier]),
        bandPoints=pts,
    )


def suggest_stage6_hand(pool, *, scored=False):
    """Deterministic optional aid suggesting a strong legal hand from {uid: design_id}."""
    usable = [(uid, d) for uid, d in pool.items() if d in FACES]
    if not usable:
        return None
    jokers = [uid for uid, d in usable if FACES[d][2] == 5][:1]
    by_face = {}
    by_rank = {}
    by_suit = {}
    for uid, d in usable:
        r, s, t = FACES[d]
        if t == 5:
            continue
        if (r, s) not in by_face or FACES[by_face[r, s][1]][2] < t:
            by_face[r, s] = (uid, d)
    for (r, s), (uid, d) in by_face.items():
        by_rank.setdefault(r, []).append((FACES[d][2], uid, d))
        by_suit.setdefault(s, []).append((FACES[d][2], r, uid, d))
    for group in by_rank.values():
        group.sort(reverse=True)
    for group in by_suit.values():
        group.sort(reverse=True)

    candidates = []
    # 1. Four/Five of a kind & triples/full houses
    ranked_groups = sorted(by_rank.items(), key=lambda item: (len(item[1]), item[0]), reverse=True)
    for r, items in ranked_groups[:6]:
        uids = [u for _, u, _ in items[:4]]
        if jokers and len(uids) <= 4:
            candidates.append(uids + jokers)
        candidates.append(uids)
        for r2, items2 in ranked_groups[:6]:
            if r2 != r and len(uids) >= 3 and len(items2) >= 2:
                candidates.append(uids[:3] + [u for _, u, _ in items2[:2]])
                if jokers and len(uids) >= 2:
                    candidates.append(uids[:2] + [u for _, u, _ in items2[:2]] + jokers)
    # 2. Flushes & straight flushes per suit
    for s, items in by_suit.items():
        if len(items) >= 5:
            candidates.append([u for _, _, u, _ in items[:5]])
        if len(items) >= 4 and jokers:
            candidates.append([u for _, _, u, _ in items[:4]] + jokers)
        suit_map = {r: u for _, r, u, _ in items}
        for high in range(14, 4, -1):
            needed = [high - k if high - k > 1 else 14 for k in range(5)]
            present = [suit_map[rk] for rk in needed if rk in suit_map]
            if len(present) == 5:
                candidates.append(present)
            elif len(present) == 4 and jokers:
                candidates.append(present + jokers)
    # 3. Cross-suit straights and top-material high cards / pairs
    rank_best = {r: items[0][1] for r, items in by_rank.items()}
    for high in range(14, 4, -1):
        needed = [high - k if high - k > 1 else 14 for k in range(5)]
        present = [rank_best[rk] for rk in needed if rk in rank_best]
        if len(present) == 5:
            candidates.append(present)
        elif len(present) == 4 and jokers:
            candidates.append(present + jokers)
    top_tier = sorted(by_face.values(), key=lambda pair: (FACES[pair[1]][2], FACES[pair[1]][0]), reverse=True)
    for size in range(1, min(5, len(top_tier)) + 1):
        candidates.append([u for u, _ in top_tier[:size]])
    if len(top_tier) <= 6:
        for size in range(1, len(top_tier) + 1):
            for combo in combinations([u for u, _ in top_tier], size):
                candidates.append(list(combo))
                if jokers and size <= 4:
                    candidates.append(list(combo) + jokers)

    best_key = None
    best_out = None
    seen = set()
    for ids in candidates:
        key = tuple(sorted(ids))
        if not ids or len(ids) > 5 or key in seen:
            continue
        seen.add(key)
        try:
            designs = [pool[u] for u in ids]
            if scored:
                from backend.scoring import hand
                res = hand(designs)
            else:
                res = evaluate_stage6(designs)
        except ValueError:
            continue
        rank_key = (res["value"] if scored else res["bandPoints"], res["score"], res["tiers"][0], -len(ids))
        if best_key is None or rank_key > best_key:
            best_key = rank_key
            best_out = dict(ids=ids, **res)
    return best_out


def encounter_rules(*, baseline=False):
    """Expand the provisional pool table once, then freeze it on event creation."""
    filename = "encounter_rules_v1.json" if baseline else "encounter_rules.json"
    cfg = json.loads(Path(__file__).with_name(filename).read_text())
    bosses = {}
    for pool in cfg.pop("pools"):
        for boss in pool.pop("bosses"):
            if boss in bosses:
                raise ValueError(f"Duplicate pool for {boss}")
            bosses[boss] = pool
    if bosses.keys() != SET["encounters"].keys():
        raise ValueError("Every catalogue encounter needs a pool")
    if any(len(w) != 5 or min(w) <= 0 for w in cfg["materials"].values()):
        raise ValueError("Expected five reachable material weights")
    for rule in bosses.values():
        if (rule["material"] not in ("low", "mid", "high") or not rule["ranks"]
                or not set(rule["ranks"]) <= set(range(2, 15))
                or not 1 <= rule.get("count", 1) <= 25
                or not 0 <= rule.get("bonusChance", 0) <= 1):
            raise ValueError("Invalid encounter pool")
    groups = {"amascut", "nex-angel-of-death", "beastmaster-durzag", "yakamaru"}
    if not cfg["rotation"] or any(not group or not set(group) <= groups for group in cfg["rotation"]):
        raise ValueError("Invalid group spotlight")
    if not set(cfg["jokerBosses"]) <= bosses.keys() or not 0 <= cfg["jokerChance"] <= 1:
        raise ValueError("Invalid Joker roll")
    return dict(cfg, bosses=bosses)


def spotlight(rules, day):
    """Zero-based 24-hour windows from the UTC event start."""
    if day < 0:
        raise ValueError("Drop predates event")
    return rules["rotation"][day % len(rules["rotation"])]


def encounter_reward(rng, rules, boss, day):
    if rules["version"] not in ("encounters-v1", "encounters-v2") or boss not in rules["bosses"]:
        raise ValueError("Unknown encounter or draw version")
    pool = rules["bosses"][boss]
    material = "spotlight" if boss in spotlight(rules, day) else pool["material"]
    count = pool.get("count", 1) + (rng.random() < pool.get("bonusChance", 0))
    tiers = rng.choices(range(5), rules["materials"][material], k=count)
    cards = [STANDARD[rng.choice(pool["ranks"]), rng.choice(SET["suits"]), tier] for tier in tiers]
    if boss in rules["jokerBosses"] and rng.random() < rules["jokerChance"]:
        cards.append(rng.choice(JOKERS))
    return cards
