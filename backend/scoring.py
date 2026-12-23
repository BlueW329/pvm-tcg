"""Competitive paired events. Pure scoring and read-only ledger projections."""
from collections import Counter
from datetime import datetime, timedelta

from backend.economy import FACES, TIERS, evaluate

WEIGHTS = (3, 4, 5, 7, 9)
BONUSES = (5, 8, 12, 16, 25)
JOKER = 5
HAND_BASE = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 14)


def binder(designs):
    counts = Counter(FACES[d][2] for d in set(designs))
    slots = [counts[i] for i in range(5)]
    base = sum(n*w for n,w in zip(slots, WEIGHTS))
    bonus = sum(b for n,b in zip(slots, BONUSES) if n == 52)
    joker = JOKER if counts[5] else 0
    return dict(slots=slots, base=base, bonus=bonus, jokerPoints=joker, binder=base+bonus+joker)


def hand(designs):
    if len(designs) != 5:
        raise ValueError("Choose exactly five cards")
    # Standard wild substitutions must use an absent face. Five of a kind
    # is the sole exception and needs all four real suits.
    result = evaluate(designs, None, {"onePerMaterial": False})
    ranks = [FACES[d][0] for d in designs if FACES[d][2] < 5]
    if len(ranks) == 4 and len(set(ranks)) == 1:
        result.update(score=[10, ranks[0]], label="Five of a kind")
    tier = result["tiers"][0]
    result.update(material=TIERS[tier], value=HAND_BASE[result["score"][0]] + 4*tier)
    return result


def visibility(db, event):
    row = db.execute("""SELECT mode,breakdown FROM board_changes WHERE event=?
                        ORDER BY id DESC LIMIT 1""", (event,)).fetchone()
    return dict(mode=row[0], breakdown=bool(row[1])) if row else dict(mode="hidden", breakdown=False)


def board(collection, points, history, mine, admin, display):
    best = Counter()
    for entry in history:
        best[entry["team"]] = max(best[entry["team"]], entry["points"])
    records = []
    for team in sorted(collection):
        score = binder(collection[team])
        records.append(dict(team=team, mine=team == mine, poker=points[team],
                            total=score["binder"] + points[team], **score))

    def order(row):
        return row["total"], row["binder"], row["slots"][4], row["slots"][3], best[row["team"]]

    mode = "full" if admin else display["mode"]
    if mode != "hidden":
        records.sort(key=order, reverse=True)
        last = None
        for index, row in enumerate(records, 1):
            if order(row) != last:
                last, position = order(row), index
            row["position"] = position
    for i, row in enumerate(records):
        if row["mine"] or admin:
            continue
        if mode != "full":
            records[i] = {k: row[k] for k in ("team", "mine", "position") if k in row}
        elif not display["breakdown"]:
            records[i] = {k: row[k] for k in ("team", "mine", "position", "total")}
    return records


def wallet(db, event, team, start, end, clock, rules):
    """Apply the daily ceiling before each spend, never to recovery credits."""
    if not team:
        return dict(ordinary=0, total=0, expires=[], nextRefill=None), None
    daily, cap = rules["tokens"], rules["cap"]
    day, balance = -1, 0
    credits = []
    for action, stamp, undone, refund, redeemed in db.execute("""
        SELECT a.id,a.created,a.undone,s.refund,used.action
        FROM team_actions a JOIN token_spends s ON s.action=a.id
        LEFT JOIN token_spends used ON used.refund=a.id AND used.team=s.team
        WHERE a.event=? AND s.team=? ORDER BY a.id""", (event, team)):
        if refund is None:
            spent_day = (datetime.fromisoformat(stamp) - start).days
            balance = min(cap, balance + daily*(spent_day-day)) - 1
            day = spent_day
        if undone and not redeemed:
            expiry = datetime.fromisoformat(undone) + timedelta(hours=rules["refundHours"])
            if expiry > clock:
                credits.append((expiry, action))
    today = (min(clock, end-timedelta(seconds=1))-start).days
    balance = min(cap, balance + daily*max(0, today-day))
    next_day = start + timedelta(days=max(0,today+1))
    refill = next_day.isoformat().replace("+00:00","Z") if next_day < end else None
    credits.sort()
    return dict(ordinary=balance, total=balance+len(credits), nextRefill=refill,
                expires=[t.isoformat().replace("+00:00","Z") for t,_ in credits]), (
                    credits[0][1] if credits else None)
