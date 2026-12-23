"""One optional collection event on the local server, with a fixed roster."""
from datetime import datetime
from threading import Lock
from time import time as viewer_clock

from backend import collector, paired
from backend.economy import binder_points
from backend.team_cards import team_eligible

VIEWER_WINDOW = 600
TIERS = ("Prismatic", "Dragon", "Rune", "Mithril", "Steel", "Bronze")
_VIEWER_LOCK = Lock()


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


def _scope_key(event):
    if not event:
        return "all"
    return event.get("id") or f"{event['name']}:{event['start']}:{event['end']}"


def standings(store, player, event, *, track_viewer=False, include_viewers=False):
    start_bound = event["start"] if event else ""
    end_bound = event["end"] if event else "Z"
    ban_start = event["start"] if event else None
    ban_end = event["end"] if event else None
    with store.connect() as db:
        team = db.execute("SELECT teamId FROM players WHERE id=?", (player,)).fetchone()[0]
        key = event.get("id") if event else None
        if key:
            registration = db.execute("SELECT team FROM registrations WHERE eventId=? AND playerId=?", (key, player)).fetchone()
            team = registration[0] if registration else None
        player_banned = bool(event and db.execute(
            "SELECT 1 FROM competition_bans WHERE playerId=? AND starts=? AND ends=?",
            (player, ban_start, ban_end)
        ).fetchone())
        params = dict(event=key, start=start_bound, end=end_bound, player=player,
                      ban_start=ban_start, ban_end=ban_end)
        scope = ":event" if key else None
        dual = paired.enabled(db, event)
        collector_mode = bool(dual and key and collector.enabled(db, key))
        event_jokers_sealed = bool(collector_mode and not collector.jokers_released(db, key))
        sealed_packs = collector.sealed_personal_packs(db)
        eligible = "0" if dual else team_eligible(scope, "h")
        rows = db.execute(f"""
            SELECT m.id, CASE WHEN :event IS NULL THEN m.teamId ELSE r.team END AS teamId,
                   COALESCE(v.name, m.id) AS name,
                   c.design_id AS designId, c.packId, c.eligible, d.kind, d.material, d.slot
            FROM players m LEFT JOIN registrations r ON r.playerId=m.id AND r.eventId=:event
            LEFT JOIN characters ch ON ch.playerId=m.id
            LEFT JOIN verified_names v ON v.characterId=ch.id
            LEFT JOIN (SELECT h.holder,h.design_id,h.packId,{eligible} AS eligible FROM held_cards h
                       JOIN active_packs p ON p.id=h.packId WHERE p.earnedAt>=:start AND p.earnedAt<:end) c
                   ON c.holder=m.id
            LEFT JOIN card_designs d ON d.design_id=c.design_id
            WHERE (:event IS NULL OR r.playerId IS NOT NULL) AND (v.name IS NOT NULL OR m.id=:player) AND NOT EXISTS (
                SELECT 1 FROM competition_bans b WHERE b.playerId=m.id AND b.starts=:ban_start AND b.ends=:ban_end
            )
        """, params).fetchall()

        board = None
        if dual and db.execute("""SELECT 1 FROM leagues WHERE event=?
                AND json_extract(rules,'$.scoring')='league-v1'""",(key,)).fetchone():
            from backend.league import play
            board = play(db, event, player, board_only=True)
        team_rows = rows
        if dual:
            paired.inventory(db, store.path)
            team_rows = [] if board else db.execute("""
                SELECT DISTINCT r.team AS teamId,NULL AS designId,NULL AS packId,NULL AS kind,NULL AS material,
                                NULL AS slot,0 AS eligible
                FROM registrations r
                WHERE r.eventId=:id AND r.team IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM competition_bans b WHERE b.playerId=r.playerId
                    AND b.starts=:start AND b.ends=:end)
                UNION ALL
                SELECT DISTINCT ownerId,designId,personal AS packId,kind,material,slot,1
                FROM team_inventory WHERE eventId=:id AND ownerId IS NOT NULL
            """, event).fetchall()
            pulls = db.execute("""
                SELECT collector,originTeam AS team,title,material,kind,number,obtainedAt,personal AS packId
                FROM team_inventory
                WHERE eventId=? AND ownerId IS NOT NULL AND reforged IS NULL
                  AND (NOT ? OR contributor<>? OR personalOpenedAt IS NOT NULL)
                ORDER BY obtainedAt DESC,packId DESC,position DESC LIMIT 8
            """, (key, int(collector_mode), player)).fetchall()
        else:
            pulls = db.execute(f"""
                SELECT COALESCE(v.name, m.id) AS collector,
                       CASE WHEN NOT {team_eligible(scope, "h", collector=True)} THEN NULL
                            WHEN :event IS NULL THEN m.teamId ELSE r.team END AS team,
                       d.title, d.material, d.kind, d.number, h.obtained_at AS obtainedAt,h.packId
                FROM held_cards h
                JOIN active_packs p ON p.id=h.packId
                JOIN card_designs d ON d.design_id=h.design_id
                JOIN players m ON m.id=h.owner_id
                LEFT JOIN registrations r ON r.playerId=m.id AND r.eventId=:event
                LEFT JOIN characters ch ON ch.playerId=m.id
                LEFT JOIN verified_names v ON v.characterId=ch.id
                WHERE p.earnedAt>=:start AND p.earnedAt<:end
                  AND (:event IS NULL OR r.playerId IS NOT NULL)
                  AND (v.name IS NOT NULL OR m.id=:player)
                  AND NOT EXISTS (
                      SELECT 1 FROM competition_bans b WHERE b.playerId=m.id AND b.starts=:ban_start AND b.ends=:ban_end
                  )
                ORDER BY h.obtained_at DESC, h.sequence DESC LIMIT 8
            """, params).fetchall()

        viewers = []
        if track_viewer or include_viewers:
            scope = _scope_key(event)
            now_ts = float(viewer_clock())
            with _VIEWER_LOCK:
                presence = getattr(store, "_hiscore_viewers", None)
                if presence is None:
                    presence = {}
                    setattr(store, "_hiscore_viewers", presence)
                expired = [k for k, ts in presence.items() if now_ts - ts > VIEWER_WINDOW]
                for k in expired:
                    del presence[k]
                if track_viewer and not player_banned:
                    presence[(scope, player)] = now_ts
                active = sorted(
                    ((pid, ts) for (sk, pid), ts in presence.items() if sk == scope),
                    key=lambda item: (-item[1], item[0])
                )
            for pid, ts in active:
                info = db.execute("""
                    SELECT COALESCE(v.name, m.id) AS name,
                           CASE WHEN ? IS NULL THEN m.teamId ELSE r.team END AS team
                    FROM players m
                    LEFT JOIN registrations r ON r.playerId=m.id AND r.eventId=?
                    LEFT JOIN characters ch ON ch.playerId=m.id
                    LEFT JOIN verified_names v ON v.characterId=ch.id
                    WHERE m.id=? AND NOT EXISTS (
                        SELECT 1 FROM competition_bans b WHERE b.playerId=m.id AND b.starts=? AND b.ends=?
                    )
                """, (key, key, pid, ban_start, ban_end)).fetchone()
                if info:
                    viewers.append(dict(
                        name=info["name"],
                        team=info["team"],
                        mine=pid == player,
                        secondsAgo=max(0, int(now_ts - ts)),
                    ))

    def rank(group, label, current):
        entries = {}
        for row in (team_rows if group == "teamId" else rows):
            group_id = row[group]
            if group_id is None:
                continue
            entry = entries.setdefault(group_id, dict(
                name=row[label],
                mine=group_id == current,
                standard=set(),
                joker=set(),
                bosses=set(),
                tiers={tier: set() for tier in TIERS},
            ))
            if row["kind"] and (group == "id" or row["eligible"]):
                if row["kind"] == "joker" and (event_jokers_sealed or row["packId"] in sealed_packs):
                    continue
                entry[row["kind"]].add(row["designId"])
                if row["kind"] == "standard":
                    entry["bosses"].add(row["slot"])
                if row["material"] in entry["tiers"]:
                    entry["tiers"][row["material"]].add(row["designId"])
        ranked = sorted(entries.values(), key=lambda e: (-len(e["standard"]), e["name"].lower()))
        previous = None
        for index, entry in enumerate(ranked, 1):
            if collector_mode and group == "teamId":
                entry["binderPoints"] = binder_points(entry["standard"])
            for kind in ("standard", "joker", "bosses"):
                entry[kind] = len(entry[kind])
            entry["tiers"] = {tier: len(designs) for tier, designs in entry["tiers"].items() if designs}
            if entry["standard"] != previous:
                previous, position = entry["standard"], index
            entry["position"] = position
        return ranked

    recent = []
    for raw in pulls:
        item = dict(raw)
        pack_id = item.pop("packId", None)
        if item["kind"] == "joker" and (event_jokers_sealed or pack_id in sealed_packs):
            item["title"] = collector.SEALED_TITLE
            item["number"] = 0
            item["sealed"] = True
        recent.append(item)

    return dict(
        event=event,
        players=rank("id", "name", player),
        teams=board["standings"] if board else rank("teamId", "teamId", team),
        visibility=board["visibility"] if board else None,
        organiser=bool(board and board["admin"]),
        recentPulls=recent,
        viewers=viewers,
    )
