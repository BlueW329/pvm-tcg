"""One optional collection event on the local server, with a fixed roster."""
from datetime import datetime


def event_window(name, start, end):
    if not any((name, start, end)):
        return None
    if not all((name, start, end)):
        raise ValueError("Supply --event, --start and --end together")
    for stamp in (start, end):
        if datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").isoformat() + "Z" != stamp:
            raise ValueError("Use UTC times such as 2026-12-21T00:00:00Z")
    if start >= end:
        raise ValueError("Event end must follow start")
    return dict(name=name, start=start, end=end)


def standings(store, player, event):
    with store.connect() as db:
        team = db.execute("SELECT teamId FROM players WHERE id=?", (player,)).fetchone()[0]
        rows = db.execute("""
            SELECT m.id, m.teamId, COALESCE(v.name, m.id) AS name, c.design_id AS designId, d.kind
            FROM players m
            LEFT JOIN characters ch ON ch.playerId=m.id
            LEFT JOIN verified_names v ON v.characterId=ch.id
            LEFT JOIN (SELECT h.holder,h.design_id FROM held_cards h
                       JOIN active_packs p ON p.id=h.packId WHERE p.earnedAt>=? AND p.earnedAt<?) c
                   ON c.holder=m.id
            LEFT JOIN card_designs d ON d.design_id=c.design_id
            WHERE (v.name IS NOT NULL OR m.id=?) AND NOT EXISTS (
                SELECT 1 FROM competition_bans b WHERE b.playerId=m.id AND b.starts=? AND b.ends=?
            )
        """, (event["start"] if event else "", event["end"] if event else "Z", player,
              event["start"] if event else None,event["end"] if event else None)).fetchall()

    def rank(group, label, current):
        entries = {}
        for row in rows:
            key = row[group]
            entry = entries.setdefault(key, dict(name=row[label], mine=key == current,
                                                 standard=set(), joker=set()))
            if row["kind"]:
                entry[row["kind"]].add(row["designId"])
        ranked = sorted(entries.values(), key=lambda e: (-len(e["standard"]), e["name"].lower()))
        previous = None
        for index, entry in enumerate(ranked, 1):
            for kind in ("standard", "joker"):
                entry[kind] = len(entry[kind])
            if entry["standard"] != previous:
                previous, position = entry["standard"], index
            entry["position"] = position
        return ranked

    return dict(event=event, players=rank("id", "name", player), teams=rank("teamId", "teamId", team))
