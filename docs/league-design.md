# Two-week clan league design

[Build order and decisions](league-roadmap.md) · [Balance checklist](league-balance.md)

**Experimental proposal.** This records the intended next iteration before implementation. See [the playable league](league.md) for current behaviour and [the original team event sketch](team-events.md) for earlier ideas. The old daily-hand schedule and simulations using unrestricted bonus ranks describe different rules.

## What should feel rewarding

Plan for 15 teams, roughly seven players each, 14 days and about 100 qualifying drops per team per day. That gives each team 1,400 drops. Everyone should have reasons to care about late pulls, including players who mainly do AFK encounters.

Most points should come from filling five 52-slot material binders, from Bronze through Dragon. Keep teams close enough for a good hand to change a close finish. Captains coordinate boss targets and trades and submit one blind hand roughly every three days, with deadlines on days 3, 6, 9, 12 and 14. The final round is shorter. Captains share their team's result. Ordinary players do not need a separate daily task.

## Team composition from signups

Balance teams using the [existing competition signup workflow](../backend/README.md#website-events). The [event and registration tables](../backend/migrations/011_events.sql) store custom questions, answers and team assignments. The [event service](../backend/events.py) provides an organiser-only export and supports manual assignment. Automatic balancing is still open.

Ask which bosses people can lead, join or want to learn, when they can play together and how much time they expect to spend on active and AFK encounters. Review **Events → Download registrations (.json)** before using **Manage teams**. Check availability overlap and backup coverage for critical boss pools. Seven individually capable players can still lack a viable group if their schedules never overlap. Keep private responses out of Git.

Build the personal and team pack loop first. See the [balance checklist](league-balance.md) for experiments to run once it works.

## Encounter rewards and spotlights

Give each encounter a recognisable rank or narrow rank pool. Draw the suit from four possibilities. Keep extra pack cards within the intended pool unless a specific exception is advertised. The number of cards per drop is open. These assignments are provisional.

| Encounter | Candidate reward |
| --- | --- |
| Giant Mole | One low rank in any of four suits. Mole would need catalogue support. |
| AFK encounters, including GWD1 and GWD2 | Low ranks 1–8 across the group |
| Nex and similar fights | 6–8 |
| Angel of Death (AoD) | 7–10, possibly also a high-rank roll |
| Amascut, Zamorak and AoD | J–K and a small Prismatic chance |
| Croesus | No dedicated rank. A rare roll across the full rank pool as a fun exception. Decide whether this includes Prismatics. |

One alternative makes Amascut the exclusive source of Kings and Queens. Compare that with the shared high-rank pool above. Specify how AoD's two pools interact, where Aces come from and whether rank 1 means Ace. An Ace earned at an AFK boss could also complete a royal. Check every intended rank and material combination for reachability before publishing the table. Preserve permanent catalogue IDs.

Limit spotlight days to group encounters. Start with Amascut and Angel of Death, with Raids as another candidate. Rotate rarity boosts to encourage teams to play together. Define the boosted materials, UTC windows and whether the bonus applies to Jokers. Use drop time so review delays and stockpiling unopened packs cannot change the reward. Compare rewards per player-hour, including group size and individual loot eligibility.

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

Aim for automatic plugin tracking, with manual submission as a permanent fallback for mobile and missed drops. Let submitters fill in the details. Explore OCR later to reduce typing. Investigate matching Adventurer's Log entries against the character, item and approximate screenshot time for provisional approval. Verify coverage, time precision, delays, duplicate handling and mobile support with real examples first. Send uncertain matches to reviewers and prevent a plugin report and a screenshot from awarding the same drop twice. Define a review grace period and how late approvals affect hand deadlines and final standings.

## Reference calculations

These reference calculations assume uniform draws. The [bingo simulation](bingo-simulation.md) uses encounter-specific odds and documents the current rehearsal settings. Scoring remains open.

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
