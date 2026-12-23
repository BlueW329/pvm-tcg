# Two-week clan league design

[Build order and decisions](league-roadmap.md) · [Balance checklist](league-balance.md)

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

The lowest ordinary card sets the material for the whole hand. Four Dragon cards and one Steel card score within the Steel range. Poker strength determines where the hand falls within its range. Adjacent ranges overlap so a strong lower-tier hand can beat a weak higher-tier hand. Illustrative bands are Bronze 2–25, Steel 15–45 and Mithril 30–55. Rune and Dragon remain open. Decide whether the result feeds placement or adds points directly.

Allow at most one Prismatic Joker per hand. Four cards of one rank plus the Joker can make five of a kind. If the weakest ordinary card is Bronze, this is a Bronze five of a kind. A possible bonus is double the standard points for that tier. Define the base and test its effect before adopting it. The Joker does not promote the hand to Prismatic. Target about half of teams naturally finding at least one Joker over the event.

The existing permanent floor compares poker strength, and its repeat check compares every sorted material, including the Joker. Changing points alone would leave the old restrictions in place. Test a legal follow-up after an early Bronze five of a kind. Decide separately how playing a card affects future use and binder credit.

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
- **Multi-card pack reveal (graphics pass).** When revisiting card graphics and the Studio overhaul, replace the plain-text multi-card list in `participant/packs.js` with a visual 3- and 4-card foil reveal and face-down card-flip spread, highlighting the promoted fourth spotlight slot.
- **Paired `.teams` database stress & recovery testing.** Rehearse and stress-test the two-file `.sqlite` + `.sqlite.teams` setup (`ATTACH DATABASE`, `dirty` flags, `pending_positions`, `503` health states during pending flushes, and paired backup/restore), and evaluate whether consolidating `team_receipts` and `team_copies` into tables inside the single primary SQLite database simplifies atomic commits and ops.
- **Stage 6 scoring & retiring legacy reward engines.** Finish Stage 6 (tier-weighted binder scoring and scored 72-hour hands), then prune or archive superseded reward paths (`standard-v1`, early shared-copy `013_league` / `if dual:` branching, and `encounters-v1/v2`) before the Studio rewrite.

## Historical reference calculations

These earlier single-roll examples assume uniform draws. Recalculate for three ordinary draws plus eligible fourth cards before using them to tune the next rehearsal. The [bingo simulation](bingo-simulation.md) uses encounter-specific odds and documents the current rehearsal settings. Scoring remains open.

- **Dragon supply.** With 1,400 independent drops, at most one Dragon per drop and 52 equally likely designs, expected filled fraction is `1 − (1 − p/52)^1400`. The two targets imply the following averages. Restricted boss pools, uneven farming and spotlights change these numbers.

  | Natural fill | Dragon chance per drop | Total Dragons | Unique slots | Spare copies |
  | --- | ---: | ---: | ---: | ---: |
  | 10% | 0.39% | 5.48 | 5.20 | 0.28 |
  | 25% | 1.07% | 14.96 | 13.00 | 1.96 |

  At the low end a 15-team event averages about four spare Dragons in total. Extra tokens cannot create stock. Concentrating drops on selected ranks creates more duplicates but may leave every team missing the same cards. Test complementary boss specialisation and cross-material trades. Check whether three identical Rune cards or five mixed Rune cards make forging the main source of Dragons.

- **Joker supply.** For 50% of teams to find at least one, independent equal-probability rolls require `1 − 0.5^(1/n)` per eligible roll. That is about 0.0495% for 1,400 rolls or 0.494% for 140. Measure the share of teams that find one by activity and boss preference. Trading changes final ownership.
- **Poker leverage.** Fifteen teams under current placement scoring give first place 15 points and last place 1 when everyone submits. Five rounds allow a 70-point swing. Compare actual top-team binder gaps with poker point gaps before fixing the weights. A small percentage of total points can still determine most winners.
- **Late pulls.** Measure how many packs on days 10–14 add a slot, enable a legal upgrade, satisfy a real trade request or improve a playable hand. Count a pack once even if it helps in several ways. Break this down by boss and by personal versus team value. A scarce Dragon binder alone says little about an ordinary Bronze pull.
- **Rehearsal.** Compare casual, AFK-heavy, coordinated spotlight and high-end teams. Track ties, teams unable to submit after a strong hand, unique slots gained per trade, unfilled offers, and winners with and without poker. Include uneven participation and a missed spotlight day.
