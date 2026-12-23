"""Private, event-scoped reward settings and the three-card draw engine."""
from datetime import datetime
import json
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.economy import JOKERS, SET, STANDARD, encounter_rules, spotlight

VERSION = "discovery-v1"
RANKS = list(range(2, 15))
EXTRA = "giant-mole"
BOSSES = set(SET["encounters"]) | {EXTRA}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Pool(Strict):
    ranks: list[int] = Field(min_length=1)
    material: str
    overflow: bool = False
    items: list[str] = Field(default_factory=list)
    # Chance by pack ordinal, with the final value repeated indefinitely.
    chances: list[float] = Field(default_factory=list)
    replacement: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def check(self):
        if not set(self.ranks) <= set(RANKS) or len(set(self.ranks)) != len(self.ranks):
            raise ValueError("Invalid native ranks")
        if any(not item.strip() for item in self.items):
            raise ValueError("Missing eligible item")
        if self.chances or self.replacement:
            if (self.overflow or len(self.replacement) != 13 or min(self.replacement) < 0
                    or not sum(self.replacement) or not self.chances
                    or not all(0 <= p <= 1 for p in self.chances)
                    or self.chances != sorted(self.chances, reverse=True)):
                raise ValueError("Invalid replacement distribution")
        return self


class Settings(Strict):
    version: str
    bosses: dict[str, Pool]
    materials: dict[str, list[int]]
    rotation: list[list[str]] = Field(min_length=1)
    stray: list[float] = Field(min_length=5, max_length=5)

    @model_validator(mode="after")
    def check(self):
        if self.version != VERSION or self.bosses.keys() != BOSSES or not self.bosses[EXTRA].items:
            raise ValueError("Check discovery version, encounter coverage and allowed items")
        if ("spotlight" not in self.materials
                or any(len(w) != 5 or min(w) < 0 or sum(w) != 10000 for w in self.materials.values())
                or any(pool.material not in self.materials or pool.material == "spotlight"
                       for pool in self.bosses.values())):
            raise ValueError("Use five material weights totalling 10000")
        if any(not group or not set(group) <= BOSSES for group in self.rotation):
            raise ValueError("Invalid rotation")
        if not all(0 <= p <= 1 for p in self.stray):
            raise ValueError("Invalid stray probabilities")
        for tier in range(5):
            reachable = {rank for pool in self.bosses.values()
                         if self.materials[pool.material][tier] for rank in pool.ranks}
            if reachable != set(RANKS):
                raise ValueError("Unreachable native ranks")
        return self


def initial():
    """Only newly created events consult the operator's file."""
    path = os.environ.get("PVM_DISCOVERY_RULES")
    if path:
        return Settings.model_validate_json(Path(path).read_bytes()).model_dump()
    # Public rehearsal uses historical pools and illustrative weights only.
    old = encounter_rules()
    pools = {boss: dict(ranks=p["ranks"], material=p["material"])
             for boss, p in old["bosses"].items()}
    pools[EXTRA] = dict(ranks=RANKS, material="low", items=["Numbing root", "30778"])
    return Settings(version=VERSION, bosses=pools, materials=old["materials"],
                    rotation=old["rotation"], stray=[0.0]*5).model_dump()


def active(db, event, initial_rules, stamp):
    row = db.execute("""SELECT revision,rules FROM discovery_revisions
        WHERE event=? AND effective<=? ORDER BY effective DESC LIMIT 1""", (event, stamp)).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, initial_rules)


def accepts(rules, boss, item):
    if rules.get("version") != VERSION:
        return boss != EXTRA
    pool = rules["bosses"].get(boss)
    return bool(pool and (not pool["items"] or item.strip().casefold() in
                          {s.strip().casefold() for s in pool["items"]}))


def progress(db, event, player, team, ranks):
    """Use original active receipts, independent of opening, spending or trades."""
    def collected(field, owner):
        return {r[0] for r in db.execute(f"""SELECT DISTINCT j.value FROM paired_awards a
            JOIN active_packs p ON p.id=a.personal, json_each(a.designs) j
            WHERE a.event=? AND a.{field}=?""", (event, owner))}

    personal = collected("contributor", player)
    shared = collected("team", team) if team else set()
    return completion(personal, shared, ranks)


def completion(personal, shared, ranks):
    counts = []
    for tier in range(5):
        required = {STANDARD[rank, suit, tier] for rank in ranks for suit in SET["suits"]}
        counts.append([len(required & personal), len(required & shared)])
    return counts


def reward(rng, rules, boss, day, ordinal, counts):
    pool = rules["bosses"][boss]
    tiers = rng.choices(range(5), rules["materials"][pool["material"]], k=3)
    if boss in spotlight(rules, day):
        tiers.append(1 + rng.choices(range(5), rules["materials"]["spotlight"])[0])
    cards, paths = [], []
    needed = len(pool["ranks"]) * len(SET["suits"])
    for tier in tiers:
        if tier == 5:
            cards.append(rng.choice(JOKERS))
            paths.append("joker")
            continue
        ranks, path = pool["ranks"], "native"
        if pool["overflow"] and counts[tier] == [needed, needed]:
            ranks, path = RANKS, "overflow"
        elif not pool["chances"] and len(ranks) < 13 and rng.random() < rules["stray"][tier]:
            ranks, path = RANKS, "stray"
        cards.append(STANDARD[rng.choice(ranks), rng.choice(SET["suits"]), tier])
        paths.append(path)
    chances = pool["chances"]
    if chances and rng.random() < chances[min(ordinal, len(chances))-1]:
        slot = rng.randrange(3)
        rank = rng.choices(RANKS, pool["replacement"])[0]
        cards[slot] = STANDARD[rank, rng.choice(SET["suits"]), 4]
        paths[slot] = "replacement"
    return cards, paths


def issue(db, rng, event, pack, team, boss, initial_rules, start):
    revision, rules = active(db, event, initial_rules, pack["earnedAt"])
    item = db.execute("""SELECT itemId FROM pack_drops JOIN drops ON dropId=drops.id
                         WHERE packId=?""", (pack["id"],)).fetchone()[0]
    if not accepts(rules, boss, item):
        raise ValueError("Ineligible encounter or item")
    player = pack["playerId"]
    ordinal = db.execute("""SELECT coalesce(max(ordinal),0)+1 FROM discovery_draws
        WHERE event=? AND player=? AND boss=?""", (event, player, boss)).fetchone()[0]
    pool = rules["bosses"][boss]
    counts = progress(db, event, player, team, pool["ranks"]) if pool["overflow"] else []
    day = (datetime.fromisoformat(pack["earnedAt"]) - datetime.fromisoformat(start)).days
    cards, paths = reward(rng, rules, boss, day, ordinal, counts)
    details = json.dumps(dict(team=team, counts=counts, paths=paths, day=day))
    return cards, (pack["id"], event, player, boss, revision, ordinal, details)


def schedule(db, event, settings, effective, actor, reason, now):
    """Append a full snapshot under the same writer lock as approvals."""
    row = db.execute("""SELECT start,end,rules FROM events JOIN paired_events ON event=id
                        WHERE id=?""", (event,)).fetchone()
    if not row or json.loads(row["rules"])["version"] != VERSION:
        raise ValueError("Choose a discovery event")
    if not db.execute("SELECT 1 FROM competition_admins WHERE playerId=?", (actor,)).fetchone():
        raise ValueError("Competition administrator required")
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    if (datetime.strptime(effective, fmt).strftime(fmt) != effective or not reason.strip()
            or not row["start"] <= effective < row["end"] or effective <= now):
        raise ValueError("Supply a reason and a future UTC time within this event")
    revision, previous = active(db, event, json.loads(row["rules"]), row["end"])
    if db.execute("SELECT 1 FROM discovery_revisions WHERE event=? AND effective>=?",
                  (event, effective)).fetchone():
        raise ValueError("Schedule revisions in order")
    if previous == settings:
        raise ValueError("No changes to schedule")
    # Keep the published calendar, item eligibility and completion targets stable.
    if previous["rotation"] != settings["rotation"] or any(
            previous["bosses"][boss][key] != settings["bosses"][boss][key]
            for boss in BOSSES for key in ("ranks", "overflow", "items")):
        raise ValueError("Cannot change eligibility, rank pools or rotation")
    db.execute("INSERT INTO discovery_revisions VALUES(?,?,?,?,?,?,?)",
               (event, revision+1, effective, now, actor, reason, json.dumps(settings)))
    return revision+1
