"""Opt-in league. All reads and decisions use the server clock and event roster."""
from collections import Counter
from datetime import datetime, timedelta
from itertools import groupby
import json
from secrets import SystemRandom
from typing import Literal

from fastapi import Depends, HTTPException, Response, Request
from pydantic import Field

from backend.team_cards import team_eligible
from backend import collector, events, paired, scoring, team_actions
from backend.reforge import RECIPES, reforge
from backend.economy import evaluate_stage6, suggest_stage6_hand, binder_points
from backend.economy import DEFAULTS, FACES, evaluate, placements, reward, validate


def issue(db, pack, row, encounter):
    league = db.execute("""SELECT l.* FROM leagues l JOIN events e ON e.id=l.event
        WHERE e.start<=? AND e.end>?""", (row["occurredAt"], row["occurredAt"])).fetchone()
    if league:
        rule = json.loads(league["rules"])["bosses"].get(encounter)
        if rule:
            designs = reward(SystemRandom(), rule)
            db.execute("INSERT INTO league_rewards VALUES(?,?,?)",
                       (pack, league["event"], json.dumps(designs)))


class Command(events.Input):
    action: Literal["reforge", "enable", "role", "preview", "submit", "withdraw", "offer", "accept", "cancel", "reject", "visibility", "settle"]
    mode: Literal["hidden", "positions", "full"] = "hidden"
    breakdown: bool = False
    spoilers: bool = False
    allowLast: bool = False
    inventory: Literal["personal", "team"] = "personal"
    recipe: Literal["targeted", "random"] | None = None
    rules: dict | None = None
    ids: list[str] = Field(default_factory=list, max_length=5)
    player: str = ""
    grant: bool = False
    target: str = ""
    want: str = ""
    offer: int = 0
    round: int = 0


def require(condition, message, code=409):
    if not condition:
        raise HTTPException(code, message)


def persist_settlement(db, invalid, scores, expired):
    """Apply the projected changes inside the caller's writer transaction."""
    if invalid:
        db.executemany("DELETE FROM league_hands WHERE event=? AND round=? AND team=? AND points IS NULL",
                       invalid)
    if scores:
        db.executemany("UPDATE league_hands SET points=? WHERE event=? AND round=? AND team=? AND points IS NULL",
                       scores)
    if expired:
        db.executemany("UPDATE league_offers SET status='expired' WHERE id=? AND status='open'", expired)


def settle_before_correction(db, event, actor):
    """Freeze closed rounds against the pre-change roster and active cards."""
    if not event or not event.get("id"):
        return
    if db.execute("""SELECT 1 FROM league_hands WHERE event=? AND points IS NULL
                     UNION ALL SELECT 1 FROM league_offers WHERE event=? AND status='open'
                     LIMIT 1""", (event["id"], event["id"])).fetchone():
        play(db, event, actor, settle=True)


def exhausted_uids(db, event):
    return play(db, event, None, exhaustion_only=True)


def play(db, event, actor, cmd=None, *, settle=False, board_only=False, spoilers=False, exhaustion_only=False):
    key = event["id"]
    now = events.now()
    action = cmd.action if cmd else "view"
    admin = bool(db.execute("SELECT 1 FROM competition_admins WHERE playerId=?", (actor,)).fetchone())
    dual = paired.enabled(db, event)
    if dual:
        require(action != "enable", "Two-pack rules are fixed at creation")
        require(not cmd or action in ("visibility","settle") or now < event["end"], "Event ended")
    if action in ("enable", "role"):
        events.organizer(db, actor)
    if action == "enable":
        validate(cmd.rules)
        require(now < event["end"], "Event ended")
        require(db.execute("INSERT OR IGNORE INTO leagues VALUES(?,?,?,?)",
                           (key, json.dumps(cmd.rules), actor, now)).rowcount, "Already enabled")
    row = db.execute("SELECT rules FROM leagues WHERE event=?", (key,)).fetchone()
    if not row:
        require(not cmd, "League disabled")
        return dict(enabled=False, admin=admin, rules=DEFAULTS if admin else None)
    rules = json.loads(row[0])
    scored = dual and rules.get("scoring") == "league-v1"
    collector_mode = dual and collector.enabled(db, key)
    # Only competitions created on the original collector preview use band scoring.
    preview_rules = collector_mode and not scored
    jokers_open = not collector_mode or collector.jokers_released(db, key)
    want_spoilers = spoilers or bool(cmd and cmd.spoilers)
    if action in ("visibility", "settle"):
        events.organizer(db, actor)
        require(scored, "Select a scored competition")
        if action == "visibility":
            db.execute("INSERT INTO board_changes(event,actor,created,mode,breakdown) VALUES(?,?,?,?,?)",
                       (key,actor,now,cmd.mode,cmd.breakdown))
    roster = {r["playerId"]: r["team"] for r in db.execute("""
        SELECT r.* FROM registrations r WHERE eventId=? AND team IS NOT NULL AND NOT EXISTS
        (SELECT 1 FROM competition_bans b WHERE b.playerId=r.playerId AND starts=? AND ends=?)""",
        (key, event["start"], event["end"]))}
    mine = roster.get(actor)
    registered = dual and bool(db.execute("SELECT 1 FROM registrations WHERE eventId=? AND playerId=?",
                                         (key,actor)).fetchone())
    require(exhaustion_only or board_only or mine or admin or registered, "Join an event team first", 403)
    if action == "role":
        # Settle outstanding hands before modifying a captain's grant.
        play(db, event, actor, settle=True)
        require(cmd.player in roster or not cmd.grant, "Assign a team first")
        db.execute("DELETE FROM league_roles WHERE event=? AND player=?", (key, cmd.player))
        if dual and not cmd.grant:
            db.execute("UPDATE team_offers SET status='expired' WHERE event=? AND proposer=? AND status='open'",
                       (key,cmd.player))
            db.execute("DELETE FROM league_hands WHERE event=? AND actor=? AND points IS NULL", (key,cmd.player))
        if cmd.grant:
            db.execute("INSERT INTO league_roles VALUES(?,?,?)", (key, cmd.player, roster[cmd.player]))
    roles = {p: t for p, t in db.execute("SELECT player,team FROM league_roles WHERE event=?", (key,))
             if roster.get(p) == t}
    teams = sorted(set(roster.values()))
    start, end, clock = map(datetime.fromisoformat, (event["start"], event["end"], now))
    interval = timedelta(hours=rules["hours"])
    current = max(0, (min(clock, end) - start) // interval + 1)
    live = start <= clock < end
    deadline = min(end, start + interval * current).isoformat().replace("+00:00", "Z")
    accrued = max(0, ((min(clock, end - timedelta(seconds=1)) - start).days + 1) * rules["tokens"])

    inventory = team_actions.holdings(db,key) if dual else {uid: (design, player) for uid, design, player in db.execute(f"""
        SELECT c.copy_id,c.design_id,c.holder FROM held_cards c
        JOIN active_packs p ON p.id=c.packId JOIN league_rewards l ON l.pack=p.id
        WHERE l.event=? AND {team_eligible("l.event")}""", (key,)) if player in roster}

    def owned(team, uid):
        return uid in inventory and (inventory[uid][1] if dual else roster[inventory[uid][1]]) == team

    # Project overdue rounds even when the scheduler hasn't run yet. Reads and
    # commands use the same history, cooldowns and available cards.
    history, previous, cooldown, pending = [], {}, {}, {}
    exhausted = {}
    points = Counter()
    invalid, scores, expired = [], [], []
    rows = db.execute("SELECT * FROM league_hands WHERE event=? ORDER BY round,team", (key,))
    for number, group in groupby(rows, key=lambda row: row["round"]):
        hands, results, unscored = {}, {}, {}
        for row in group:
            team = row["team"]
            hand = json.loads(row["hand"])
            if dual and not scored and not collector_mode and (not live or number != current):
                # Stage 5 reserves a rehearsal hand only. No scoring yet.
                invalid.append((key,number,team))
                continue
            if row["points"] is not None:
                results[team] = row["points"]
            elif roles.get(row["actor"]) != team or not all(owned(team, uid) for uid in hand["ids"]):
                invalid.append((key, number, team))
                continue
            elif live and number >= current:
                pending[team] = hand
                continue
            else:
                unscored[team] = hand
            hands[team] = hand
        if unscored:
            awards = ({t:h["value"] for t,h in unscored.items()} if scored
                      else {t:h["bandPoints"] for t,h in unscored.items()} if preview_rules
                      else placements(unscored, len(teams), rules["points"]))
            for team, score in awards.items():
                results[team] = score
                scores.append((score, key, number, team))
        for team, hand in hands.items():
            history.append(dict(team=team, round=number, points=results[team], **hand))
            points[team] += results[team]
            previous[team] = hand
            for uid, design in zip(hand["ids"], hand["designs"], strict=True):
                if preview_rules or (scored and (rules.get("exhaustAll") or FACES[design][2] == 5)):
                    exhausted[uid] = number
                else:
                    cooldown[uid] = number + rules["cooldown"]

    if exhaustion_only:
        return exhausted
    if scored:
        collection = {t:set() for t in teams}
        for design, owner in inventory.values():
            if owner in collection:
                collection[owner].add(design)
        display = scoring.visibility(db, key)
        standings = scoring.board(collection, points, history, mine, admin, display)
        if board_only:
            return dict(standings=standings, visibility=display, admin=admin)
        wallet, payment = scoring.wallet(db, key, mine, start, end, clock, rules)

    def playable(uid):
        return uid not in exhausted and cooldown.get(uid, 0) < current

    reserved = {uid for hand in pending.values() for uid in hand["ids"]}
    used, offers = Counter(), []
    offer_table = "team_offers" if dual else "league_offers"
    for r in db.execute(f"SELECT * FROM {offer_table} WHERE event=? ORDER BY id", (key,)):
        offer = dict(r)
        src, dst, x = r["src"], r["dst"], r["offered"]
        if r["status"] == "open":
            if (r["expires"] <= now or roles.get(r["proposer"]) != src or dst not in teams
                    or not owned(src, x) or (not dual and inventory[x][1] != r["owner"])):
                expired.append((r["id"],))
                offer["status"] = "expired"
            else:
                reserved.add(x)
                if not scored:
                    used[src] += 1
        if not scored and r["status"] == "accepted":
            used.update([src, dst])
        if admin or mine in (src, dst):
            offers.append(offer)

    if settle:
        if dual:
            db.executemany("UPDATE team_offers SET status='expired' WHERE id=? AND status='open'", expired)
        persist_settlement(db, invalid, scores, [] if dual else expired)
        if cmd is None:
            return

    forged = dict(db.execute("SELECT output,recipe FROM team_actions WHERE event=? AND output IS NOT NULL",
                             (key,))) if dual else dict(db.execute("""SELECT f.output,f.recipe FROM reforges f
        JOIN card_copies c ON c.copy_id=f.output JOIN league_rewards l ON l.pack=c.packId
        WHERE l.event=?""", (key,)))
    for offer in offers:
        offer["reforged"] = forged.get(offer["offered"])
    personal = team_actions.personal(db,key,actor) if dual and live else {}
    eligible = {uid: design for uid, (design, owner) in inventory.items()
                if live and owner == (mine if dual else actor) and uid not in forged and uid not in reserved
                and playable(uid) and FACES[design][2] < 4}
    if action not in ("view", "enable", "role", "visibility", "settle"):
        require(live and current == cmd.round, "Round changed or closed. Refresh.")
        if action == "reforge":
            require(mine or registered, "Register first", 403)
            if dual and cmd.inventory == "team":
                require(actor in roles, "Captain required", 403)
                if scored and not cmd.allowLast:
                    remaining = {design for uid,(design,owner) in inventory.items()
                                 if owner == mine and uid not in cmd.ids}
                    require(remaining == collection[mine], "Confirm spending the last team copy first")
                receipt = team_actions.forge(db,key,actor,mine,now,cmd.recipe,cmd.ids,eligible)
            else:
                require(cmd.inventory == "personal", "Shared-copy league")
                receipt = reforge(db, event, actor, now, cmd.recipe, cmd.ids, personal if dual else eligible)
            return dict(play(db, event, actor, spoilers=want_spoilers), receipt=receipt)
        require(mine and actor in roles, "Captain or deputy required", 403)
        if action in ("preview", "submit", "withdraw"):
            if action == "withdraw":
                db.execute("DELETE FROM league_hands WHERE event=? AND team=? AND round=?", (key, mine, current))
            else:
                prior = pending.get(mine, {}).get("ids", [])
                if collector_mode:
                    require(not any(uid in exhausted for uid in cmd.ids), "Exhausted cards cannot be played")
                require(len(set(cmd.ids)) == len(cmd.ids) and all(
                    owned(mine, uid) and playable(uid) and
                    (uid not in reserved or uid in prior) for uid in cmd.ids), "Unavailable card")
                designs = [inventory[uid][0] for uid in cmd.ids]
                require(jokers_open or not any(collector.is_joker(d) for d in designs),
                        "Sealed Jokers cannot be played until released")
                hand = (scoring.hand(designs) if scored else evaluate_stage6(designs) if preview_rules else
                        evaluate(designs, previous.get(mine), DEFAULTS if dual else rules))
                if action == "preview":
                    return hand
                db.execute("INSERT OR REPLACE INTO league_hands VALUES(?,?,?,?,?,NULL)",
                           (key, current, mine, actor, json.dumps(dict(ids=cmd.ids, **hand))))
        elif action == "offer":
            require(cmd.target in teams and cmd.target != mine and cmd.want in FACES, "Invalid destination")
            require(len(cmd.ids) == 1 and owned(mine, cmd.ids[0]) and cmd.ids[0] not in reserved,
                    "Choose an unreserved card")
            require(scored or used[mine] < accrued, "No tokens left")
            x = cmd.ids[0]
            require(jokers_open or not any(collector.is_joker(d) for d in (cmd.want, inventory[x][0])),
                    "Sealed Jokers cannot be traded until released")
            require(not (scored or preview_rules) or playable(x), "Exhausted or cooling card")
            if dual:
                db.execute("""INSERT INTO team_offers(event,src,dst,proposer,want,offered,design,expires,created)
                    VALUES(?,?,?,?,?,?,?,?,?)""", (key,mine,cmd.target,actor,cmd.want,x,inventory[x][0],deadline,now))
                return play(db,event,actor)
            db.execute("""INSERT INTO league_offers(event,src,dst,proposer,owner,want,offered,design,status,expires,created)
                VALUES(?,?,?,?,?,?,?,?,'open',?,?)""",
                (key, mine, cmd.target, actor, inventory[x][1], cmd.want, x, inventory[x][0], deadline, now))
        else:
            offer = next((o for o in offers if o["id"] == cmd.offer and o["status"] == "open"), None)
            require(offer and mine == offer["src" if action == "cancel" else "dst"], "Offer unavailable")
            swap = None
            if action == "accept":
                if scored:
                    source, source_payment = scoring.wallet(db, key, offer["src"], start, end, clock, rules)
                    require(min(wallet["total"], source["total"]) > 0, "Both teams need a trade token")
                    require(playable(offer["offered"]) and len(cmd.ids) == 1 and playable(cmd.ids[0]),
                            "Exhausted or cooling card")
                else:
                    require(used[mine] < accrued, "No tokens left")
                require(len(cmd.ids) == 1 and owned(mine, cmd.ids[0]) and cmd.ids[0] not in reserved
                        and inventory[cmd.ids[0]][0] == offer["want"], "Select the requested card")
                y = cmd.ids[0]
                if collector_mode:
                    require(playable(y) and playable(offer["offered"]), "Exhausted cards cannot be traded")
                    require(jokers_open or not any(collector.is_joker(d) for d in (offer["want"],offer["design"])),
                            "Sealed Jokers cannot be traded until released")
                if dual:
                    exchange = db.execute("""INSERT INTO team_actions(event,actor,created,src,dst,offer,inputs)
                        VALUES(?,?,?,?,?,?,?)""",(key,actor,now,offer["src"],mine,cmd.offer,
                                                   json.dumps([offer["offered"],y]))).lastrowid
                    if scored:
                        db.executemany("INSERT INTO token_spends(action,team,refund) VALUES(?,?,?)",
                                       [(exchange,mine,payment),(exchange,offer["src"],source_payment)])
                else:
                    swap = db.execute("""INSERT INTO trade_swaps(starts,ends,a,b,x,y,created)
                        VALUES(?,?,?,?,?,?,?)""", (event["start"], event["end"], offer["owner"],
                        inventory[y][1], offer["offered"], y, now)).lastrowid
            state = dict(accept="accepted", cancel="cancelled", reject="rejected")[action]
            if dual:
                db.execute("UPDATE team_offers SET status=?,responder=? WHERE id=?", (state,actor,cmd.offer))
            else:
                db.execute("UPDATE league_offers SET status=?,swap=?,responder=? WHERE id=?",
                           (state, swap, actor, cmd.offer))
        return play(db, event, actor, spoilers=want_spoilers)

    show_spoilers = not collector_mode or (want_spoilers and (admin or actor in roles))
    unrevealed = {
        f"{team_pack}-{slot}"
        for team_pack, count in db.execute("""
            SELECT a.teamPack, json_array_length(a.designs)
            FROM paired_awards a JOIN packs p ON p.id=a.personal
            WHERE a.event=? AND a.contributor=? AND p.openedAt IS NULL
        """, (key, actor))
        for slot in range(count)
    } if collector_mode else set()
    actor_contributed = {
        f"{team_pack}-{slot}"
        for team_pack, count in db.execute("""
            SELECT teamPack, json_array_length(designs)
            FROM paired_awards WHERE event=? AND contributor=?
        """, (key, actor))
        for slot in range(count)
    } if collector_mode else set()

    collection = {t: set() for t in teams}
    cards = []
    hidden_count = 0
    for uid, (design, player) in inventory.items():
        team = player if dual else roster[player]
        if team not in collection:
            continue
        if not (collector_mode and not jokers_open and FACES[design][2] == 5):
            collection[team].add(design)
        if team == mine:
            if collector_mode and not show_spoilers and uid in unrevealed:
                hidden_count += 1
                continue
            if collector_mode and not jokers_open and FACES[design][2] == 5:
                cards.append(dict(
                    id=uid, design=collector.SEALED_DESIGN_ID, sealed=True, playable=False,
                    reserved=False, until=0, exhausted=False, forgeable=False, reforged=None,
                    mine=uid in actor_contributed,
                ))
            elif collector_mode:
                cards.append(dict(
                    id=uid, design=design, reserved=uid in reserved, until=0,
                    exhausted=uid in exhausted, exhaustedRound=exhausted.get(uid),
                    forgeable=uid in eligible, reforged=forged.get(uid),
                    mine=uid in actor_contributed,
                ))
            else:
                cards.append(dict(id=uid, design=design, reserved=uid in reserved, until=cooldown.get(uid, 0),
                                  forgeable=uid in eligible, reforged=forged.get(uid), mine=player == actor))
    if preview_rules:
        standings = [dict(team=t, poker=points[t], binder=binder_points(collection[t]),
                          unique=len(collection[t]), total=points[t]+binder_points(collection[t])) for t in teams]
        standings.sort(key=lambda s: -s["total"])
    elif not scored:
        standings = [dict(team=t, poker=points[t], unique=len(collection[t]),
                          total=points[t] + rules.get("collectionPoints",0) * len(collection[t])) for t in teams]
        standings.sort(key=lambda s: -s["total"])
    else:
        rules = dict(rules, weights=scoring.WEIGHTS, bonuses=scoring.BONUSES,
                     joker=scoring.JOKER, handBase=scoring.HAND_BASE)
    names = {}
    if admin:
        names = dict(db.execute("""SELECT r.playerId,v.name FROM registrations r
            JOIN characters c ON c.playerId=r.playerId JOIN verified_names v ON v.characterId=c.id
            WHERE r.eventId=?""", (key,)))
    extra = {}
    if collector_mode:
        prior = set(pending.get(mine, {}).get("ids", []))
        playable_pool = {
            c["id"]: c["design"] for c in cards
            if not c.get("sealed") and not c.get("exhausted")
            and (not c["reserved"] or c["id"] in prior)
        }
        extra = dict(
            collector=True,
            jokersReleased=jokers_open,
            spoilers=bool(show_spoilers),
            hiddenCount=hidden_count,
            totalRounds=max(1, ((end-start-timedelta(microseconds=1)) // interval)+1),
            suggestedHand=suggest_stage6_hand(playable_pool, scored=scored) if (live and actor in roles and playable_pool) else None,
        )
    return dict(enabled=True, dual=dual, scored=scored, **extra, visibility=display if scored else None,
                wallet=wallet if scored else None, day=(clock-start).days+1 if live else None,
                changes=[dict(x) for x in db.execute("""SELECT actor,created,mode,breakdown FROM board_changes
                    WHERE event=? ORDER BY id DESC""",(key,))] if scored and admin else [],
                registered=registered, personal=[dict(id=k,design=v,forgeable=True) for k,v in personal.items()],
                names=names, admin=admin, captain=actor in roles, team=mine, teams=teams,
                round=current if live else None, deadline=deadline, tokens=wallet["total"] if scored else accrued-used[mine],
                cards=cards, recipes=RECIPES, hand=pending.get(mine), previous=previous.get(mine), history=history,
                offers=offers, rules=rules, standings=standings,
                roster=roster if admin else {}, roles=roles if admin else {},
                submissions=pending if admin and mine is None and not scored else {})


def install_league(app, store, identify):
    from backend.competition import banned

    @app.get("/api/v1/league")
    @app.post("/api/v1/league")
    def league(request: Request, response: Response, command: Command | None = None,
               spoilers: bool = False, actor: str = Depends(identify), event=Depends(events.selected_event)):
        require(event and event.get("id"), "Select a competition", 404)
        require(request.method == "POST" or command is None, "Use POST for actions", 405)
        if command:
            require(request.headers.get("X-PvM-Event") == event["id"], "Choose an explicit event", 422)
        response.headers["Cache-Control"] = "no-store"
        try:
            write = command is not None and command.action != "preview"
            with store.connect(write=write) as db:
                if not write:
                    db.execute("PRAGMA query_only=ON")
                require(not banned(db, actor, event), "Competition access revoked", 403)
                return play(db, event, actor, command, settle=write, spoilers=spoilers)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
