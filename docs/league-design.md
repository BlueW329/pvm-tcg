# Two-week clan league design

[Build order and decisions](league-roadmap.md) · [Pre-balance TODO](#known-bugs-to-fix-before-build--live-todo) · [Balance checklist](league-balance.md)

**Experimental proposal.** This records the intended next iteration before implementation. See [the playable league](league.md) for current behaviour and [the original team event sketch](team-events.md) for earlier ideas. The old daily-hand schedule and simulations using unrestricted bonus ranks describe different rules.

## What should feel rewarding

Plan for 15 teams, roughly seven players each, 14 days and about 100 qualifying drops per team per day. Use 1,400 drops as a sensitivity case. Last bingo capped credits and cannot establish uncapped volume. Everyone should have reasons to care about late pulls, including players who mainly do AFK encounters.

Most points should come from filling five 52-slot material binders, from Bronze through Dragon. Keep teams close enough for a good hand to change a close finish. Captains coordinate boss targets and trades and submit one blind hand roughly every three days, with deadlines on days 3, 6, 9, 12 and 14. The final round is shorter. Captains share their team's result. Ordinary players do not need a separate daily task.

## Team composition from signups

Balance teams using the [existing competition signup workflow](../backend/README.md#website-events). The [event and registration tables](../backend/migrations/011_events.sql) store custom questions, answers and team assignments. The [event service](../backend/events.py) provides an organiser-only export and supports manual assignment. Automatic balancing is still open.

Ask which bosses people can lead, join or want to learn, when they can play together and how much time they expect to spend on active and AFK encounters. Review **Events → Download registrations (.json)** before using **Manage teams**. Check availability overlap and backup coverage for critical boss pools. Seven individually capable players can still lack a viable group if their schedules never overlap. Keep private responses out of Git.

Build the personal and team pack loop first. See the [balance checklist](league-balance.md) for experiments to run once it works.

## Encounter rewards and spotlights

**Final design for the next rehearsal.** New paired events use the [discovery draw engine](league-awards.md#encounter-draws-for-paired-events). The [previous calibration](bingo-simulation.md) describes the historical model. Historical events stay on their original versions.

Each verified qualifying boss unique, including duplicates and eligible chests, earns three ordinary cards. Count distinct qualifying items, even when they drop together. Ignore personal loot-beam value settings. On the active group encounter's UTC spotlight day, add a fourth independent draw from a boosted distribution and promote that draw exactly one tier. Bronze becomes Steel, Steel becomes Mithril, Mithril becomes Rune, Rune becomes Dragon and Dragon becomes a Prismatic Joker. Only the fourth card can yield a Joker. The first three draws keep their usual odds.

Use the verified drop timestamp for roster eligibility, spotlight and the effective rules version. At approval, freeze one ordered result for both owners, credit the team immediately and let the player choose when to reveal their copy. Take a single snapshot of prior eligible progress before generating any slot. A pack cannot change its own eligibility. Unopened awards count for future reward progress independently of displayed personal standings.

### Discovery and competitive fairness

Publish qualification requirements, scoring, the spotlight calendar and the possibility of unusual rewards and global adjustments. Let players infer which encounters provide particular cards. Keep live encounter pools, thresholds, weights, exception results and cross-team pull analytics in organiser-controlled storage. Public fixtures must use synthetic examples. Validate the public website, client assets, API and exports for accidental disclosures. Existing public code and Git history expose earlier experiments, so use fresh private settings.

Use the same rules for all teams. Record each adjustment with its author, reason, before and after values, version and future UTC start. No backdating or selective team boosts. Keep past versions for delayed approvals. Publish a change history after the event. An unusual award alone is never evidence of a bad submission.

### Acceptance checks

- Confirm identical paired results through late approvals, retry, transfer, reversal and personal opening. Serialize awards affecting the same progress and record their order. A retry or repair must reuse its original draw.
- Check every intended slot is reachable. Compare targeted farming with random play, including coordinated groups, repeated easy encounters, missed spotlights and roster moves.
- Measure natural Dragon designs out of 52 and teams with at least one natural Joker before trades or upgrades. Track team copies once. Include duplicate supply and rewards per participant-hour.
- Keep optional artwork compatible with the four suits, five materials, existing hand evaluator and permanent catalogue IDs.

## Poker and Jokers

See [Phase 6 scoring](league-awards.md#scoring-and-visibility) for the full points table and reveal controls. The lowest ordinary material sets the scoring band. Bronze five of a kind scores 14, equal to a Steel royal flush. Every settled team copy, including a Joker, remains in the binder and cannot play again during that event. Target about half of teams naturally finding at least one Joker over the event.

## Ownership, trades and reforging

Captains trade for the team using shared tokens. Consider distributing more tokens toward the end if useful exchanges are being blocked. Negotiation, alliances and some drama are intentional. Decide what constitutes feeding and whether to publish a trade log.

Aim for about 10% natural Dragon completion toward the end, with 10–25% as the range to explore before trading. Dragon duplicates are mainly trade goods. Track natural pulls, reforges and trades separately. Record both raw completion and completion after reforging without trades.

**Two-pack rehearsal.** Each qualifying drop awards two packs, one personal and one competitive. Store individual and team ownership in separate databases. Captains trade and reforge team cards while personal souvenirs remain intact. Older shared-copy events retain their original inventory model.

Give both packs the same source drop reference and distinct identities. Each database should recognise a retry, so a failed second award can be repaired without duplicating the first. Trace both awards during corrections, backup and restore. At 1,400 qualifying drops per team, the team economy receives 1,400 packs and members collectively receive another 1,400 personal packs.

The [approved award rules](league-awards.md) mirror one draw across independent packs. Credit the team automatically. Only the player opens the personal pack. Captains reforge competitive copies and players reforge personal copies independently. Preserve the transfer rule. Earlier cards remain personal only, even after a return move. The new team receives only later qualifying acquisitions. The [rehearsal correction policy](league-awards.md) unwinds dependent actions and returns valid payments.

Retain single-generation reforging. Matching inputs are expected to be scarce. Test that assumption separately for identical designs and mixed designs of one material in the pooled team inventory. Keeping one natural copy of each spent design is an optional binder safeguard.

## Drop verification roadmap

Use an encounter-scoped dropdown menu of qualifying items on the drop submission form instead of free-text item entry, so players only submit eligible items and typos cannot pass upload only to fail `discovery.accepts()` at verifier approval. Aim for automatic plugin tracking later, with manual submission as a permanent fallback for mobile and missed drops. Explore OCR later to reduce form steps. Investigate matching Adventurer's Log entries against the character, item and approximate screenshot time for provisional approval. Verify coverage, time precision, delays, duplicate handling and mobile support with real examples first. Send uncertain matches to reviewers and prevent a plugin report and a screenshot from awarding the same drop twice. Define a review grace period and how late approvals affect hand deadlines and final standings.

## Implementation reminders

- **Drop item dropdown on submit.** Populate the claim form's item field from an encounter-filtered dropdown of qualifying drops (matching `discovery` item eligibility at upload time) rather than free-text input, avoiding unapprovable pending claims.
- **Multi-card pack reveal.** The player can skip or replay the foil tear and staggered flips, inspect a copy and return to the same spread. Low power and reduced motion show the final spread immediately. The opened receipt identifies a discovery spotlight fourth slot even after the rotation changes. A sealed spotlight Joker stops at a matte-black sleeve until the [audited organiser release](collector-experience.md#3-sealed-prismatic-joker-reveal). Keep unreleased artwork and captions out of the public catalogue.
- **Paired `.teams` database stress & recovery testing.** Rehearse and stress-test the two-file `.sqlite` + `.sqlite.teams` setup (`ATTACH DATABASE`, `dirty` flags, `pending_positions`, `503` health states during pending flushes, and paired backup/restore), and evaluate whether consolidating `team_receipts` and `team_copies` into tables inside the single primary SQLite database simplifies atomic commits and ops.
- **Retiring legacy reward engines.** After verifying Stage 6 on the host, evaluate how to archive superseded reward paths (`standard-v1`, early shared-copy `013_league` / `if dual:` branching, and `encounters-v1/v2`) before the Studio rewrite.

## Known bugs to fix before build / live (TODO)

- [ ] **Review [Kilkka’s independent test report](<PvM TCG - Independent Test Report.pdf>) against current behaviour.** For any finding that isn’t an obvious bug, confirm the intended behaviour with the event organiser before changing code. Record the decision alongside the finding number, especially for team moves, reversals and card exhaustion.

Keep features frozen through rehearsal. Reproduce each reported bug on the current commit and record a passing regression test before closing it. Verify every item before building a release package or running a live competition.

### Fix before the private test

- [ ] **Preserve screenshots after a successful database commit.** Add a regression test that interrupts team delivery for approval A and keeps it unavailable while a player uploads claim B. After recovery and restart, B must still be reviewable with its original and preview, and A must have exactly one personal pack and one team pack. Clean up staged files if the upload transaction rolls back. Retry A independently. Confirm that B gets a usable receipt and a duplicate submission points to the same intact claim.
- [ ] **Check for score spoilers in League and Hiscores.** In `backend/league.py:play`, standings are calculated before the spoiler filter. `backend/standings.py` also requests the board directly. Record the UI and API responses before and after awarding one unopened team pack that adds a new Dragon. With spoilers off, check whether score changes, tier counts or rank changes give away the pull. Mask revealing changes until reveal while keeping immediate team credit. Verify captain opt-in still works and opening the pack reconciles the displayed score without awarding points twice.

- [ ] **Over-broad poker hand voiding on late bans, moves and reversals (`backend/team_actions.py:impact`).** Unwinding a tainted exchange (`ids = [x, y]`) adds the counterparty's clean card `y` to the flat `touched` set (`touched.update(ids)`) so subsequent spends of `y` by the tainted recipient unwind, but `impact()` then tests `league_hands` across **all rounds** against that flat `touched` set without checking *when* `y` became tainted or whether `row["team"]` legitimately held all five `ids` at that round's deadline:
  - With `exhaustAll: false` (cooldown mode), an innocent team that legitimately played clean `y` in Round 1, rested it in Round 2 and traded `y` to a later-banned player in Round 3 has its clean Round 1 score retroactively zeroed.
  - Even with `exhaustAll: true`, if clean `y` round-trips (`Team B → Cheater Team A → Team B`) and Team B plays `y` in a later round, unwinding both exchanges leaves `y` legitimately owned by Team B, yet `y in touched` still zeroes Team B's hand (while `league.play` keeps all five cards in that voided hand permanently exhausted).
  - *Fix:* Replay surviving (non-revoked, non-undone) holdings up to each round's deadline—or track per-UID taint windows—so a settled or pending hand is only voided if `row["team"]` did not legitimately hold all five `ids` for that round. Also confirm organiser policy on whether teammates' clean cards in a genuinely tainted voided hand (`points = 0`) should remain exhausted or be released.

### Smaller fixes before rehearsal

- [ ] **`settle_before_correction` skips overdue `team_offers` in two-pack events (`backend/league.py:settle_before_correction`).** Unlike `backend/settle_league.py`, `settle_before_correction()` only checks `league_hands WHERE points IS NULL` and `league_offers WHERE status='open'`, omitting `team_offers WHERE event=? AND status='open'`. In `dual` competitions, if a round deadline has passed without a pending `league_hands` row or scheduled settlement run, bans, moves and pack reversals skip pre-correction settlement and inspect already-expired `team_offers` as `open`. Test the interval between the deadline and the next scheduled settlement. Verify the offer displays as expired, cannot be accepted and is settled before a correction.
- [ ] **Posting a two-pack trade offer resets spoiler mode (`backend/league.py:play`).** Inside `elif action == "offer":`, the early `if dual:` return calls `play(db, event, actor)` without `spoilers=want_spoilers`, silently resetting `spoilers` to `False` and re-hiding a captain's unopened team cards immediately after submitting an offer.
- [ ] **Replaced Joker art 404s past released events while a new event is sealed (`backend/local.py`, `backend/collector.py`, `022_released_art.sql`).** When a Joker's art or flavour is replaced ahead of a new sealed collector event, `hidden_art()` flags that `design_id` (`current_joker_art EXCEPT released_joker_art`), and `/data/base-set.json` + `/data/designs/{design_id}/{face}` omit/404 the design completely instead of falling back to the previously published `released_joker_art` snapshot—hiding already-released art in all-time and prior-event binders until the new event unseals.
- [ ] **Unnormalized `datetime-local` `:00Z` concatenation and dead `#leagueRules` ternary (`participant/events.js`, `participant/league.js`).** Competition creation (`f.get(k)+':00Z'`) and reward-revision scheduling (`f.get('effective')+':00Z'`) fail with HTTP 422 (`YYYY-MM-DDTHH:MM:SS:00Z`) if a browser or prefill supplies seconds; normalize timestamps the same way `participant/claims.js` does. Also remove the unreachable `league.scored` prose branch inside `if (!league.enabled)` in `participant/league.js` where `#enableLeague` parses `#leagueRules` with `JSON.parse()`.

### Set rules before creating the test event

- [ ] **Define qualifying drops per boss.** Review the pools in `backend/discovery.py` before event creation locks the lists. Giant Mole has Numbing root (30778) in the sample setup. Flag any other boss left unrestricted unless that is intentional. Use provisional lists for testing and defer odds tuning.
- [ ] **Show eligibility before upload.** Display the selected boss’s qualifying items or an explicit unrestricted label on the web submission form. Test one allowed item and one excluded item against the same rules used by reviewers.
- [ ] **Decide how to score a genuinely invalid hand.** If a team unknowingly plays a revoked card, decide whether it loses the hand and whether its other four cards remain exhausted. Publish the decision and test pending and settled hands separately. A clean card legitimately held at the deadline must survive an unrelated reversal.

### Event reliability priorities

Use synthetic claims and screenshots for recovery tests and both rehearsals.

- [ ] **Back up and restore screenshots with the database.** Pair each event snapshot with a separate private backup of `pilot.sqlite.evidence/` as described in the [recovery guide](drop-review.md). Restore both on a clean machine and open a pending claim. Check the original against its stored hash and confirm the preview loads.
- [ ] **Increase backup frequency during the event.** Choose the maximum amount of play the clan can afford to lose. Shorten the [daily backup interval](../deploy/pvm-tcg-backup.timer) accordingly and check that retention still covers the intended recovery window. Verify the newest off-host backup meets that limit and can be restored.

### Run the private test before the full rehearsal

- [ ] **Run a no-prize event with 2–3 teams.** Verify Discord sign-in on the test host, team registration, web screenshot upload, review and delivery. Leave one pack unopened, trade a card, submit a captain’s hand and settle through final standings. Check that the team can progress without every player opening packs.
- [ ] **Exercise failures mid-event.** Repeat the stuck-delivery and concurrent upload case above. Restart the server, retry delivery, reverse a drop and ban a test player after a trade. Compare both inventories, token balances, hands and scores with expected results after each step. Repeat recovery to check that no action runs twice.
- [ ] **Rehearse a full event on the intended host.** Use an isolated copy with 15 teams of seven and about 21,000 qualifying drops across 14 simulated days. Run concurrent uploads, approvals and pack openings during a backup. Interrupt team delivery, restart and retry. Verify both inventories, pending screenshots and standings against the expected results, with no missing or duplicate awards.
- [ ] **Start balancing only after both runs pass.** Record the commit, test data, expected and actual scores, review queue peak and restore result. Require correct scores, intact evidence, no lost or duplicate awards and a successful clean restore. Rerun failed cases after fixes.

## Historical reference calculations

These earlier single-roll examples assume uniform draws. Recalculate for three ordinary draws plus eligible fourth cards before using them to tune the next rehearsal. The [bingo simulation](bingo-simulation.md) uses encounter-specific odds and documents the current rehearsal settings. New events use Phase 6 scoring.

- **Dragon supply.** With 1,400 independent drops, at most one Dragon per drop and 52 equally likely designs, expected filled fraction is `1 − (1 − p/52)^1400`. The two targets imply the following averages. Restricted boss pools, uneven farming and spotlights change these numbers.

  | Natural fill | Dragon chance per drop | Total Dragons | Unique slots | Spare copies |
  | --- | ---: | ---: | ---: | ---: |
  | 10% | 0.39% | 5.48 | 5.20 | 0.28 |
  | 25% | 1.07% | 14.96 | 13.00 | 1.96 |

  At the low end a 15-team event averages about four spare Dragons in total. Extra tokens cannot create stock. Concentrating drops on selected ranks creates more duplicates but may leave every team missing the same cards. Test complementary boss specialisation and cross-material trades. Check whether three identical Rune cards or five mixed Rune cards make forging the main source of Dragons.

- **Joker supply.** For 50% of teams to find at least one, independent equal-probability rolls require `1 − 0.5^(1/n)` per eligible roll. That is about 0.0495% for 1,400 rolls or 0.494% for 140. Measure the share of teams that find one by activity and boss preference. Trading changes final ownership.
- **Poker leverage.** Fifteen teams under legacy placement scoring give first place 15 points and last place 1 when everyone submits. Five rounds allow a 70-point swing. Compare actual top-team binder gaps with poker point gaps before fixing the weights. A small percentage of total points can still determine most winners.
- **Late pulls.** Measure how many packs on days 10–14 add a slot, enable a legal upgrade, satisfy a real trade request or improve a playable hand. Count a pack once even if it helps in several ways. Break this down by boss and by personal versus team value. A scarce Dragon binder alone says little about an ordinary Bronze pull.
- **Rehearsal.** Compare casual, AFK-heavy, coordinated spotlight and high-end teams. Track ties, teams unable to submit after a strong hand, unique slots gained per trade, unfilled offers, and winners with and without poker. Include uneven participation and a missed spotlight day.
