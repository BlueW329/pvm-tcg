# Two-week clan league design

**Experimental proposal.** This records the intended next iteration before implementation. See [the playable league](league.md) for current behaviour and [the original team event sketch](team-events.md) for earlier ideas. The old daily-hand schedule and simulations using unrestricted bonus ranks describe different rules.

## What should feel rewarding

Plan for 15 teams, roughly seven players each, 14 days and about 100 qualifying drops per team per day. That gives each team 1,400 drops. Everyone should have reasons to care about late pulls, including players who mainly do AFK encounters.

Most points should come from filling five 52-slot material binders, from Bronze through Dragon. Keep teams close enough for a good hand to change a close finish. Captains coordinate boss targets and trades and submit one blind hand roughly every three days, with deadlines on days 3, 6, 9, 12 and 14. The final round is shorter. Captains share their team's result. Ordinary players do not need a separate daily task.

The scoring formula is open. Decide how much each distinct slot, completed binder and owned Prismatic should be worth, whether to count current holdings or discoveries, and when to freeze results. Watch for a single missing slot deciding a large completion bonus. Counting every discovery could let teams pass the same rare card around for permanent credit.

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

Rotate spotlight days among group bosses to improve rarity and encourage teams to play together. Define the boosted materials, UTC windows and whether the bonus applies to Jokers. Use drop time so review delays and stockpiling unopened packs cannot change the reward. Compare rewards per player-hour, including group size and individual loot eligibility.

## Poker and Jokers

The lowest ordinary material played sets the hand's rarity. Higher rarity should beat lower rarity. Specify whether this applies across all poker categories or only within a category. Test a Dragon single against a Bronze royal and a Rune pair against a Steel straight flush. The current game accepts partial hands, so this decision matters.

Keep the permanent floor, repeat restrictions and one-round copy cooldown under review together. Decide whether the floor compares the same values as round placement. A high finish should leave a deliberate path for the next round.

Allow at most one Prismatic Joker per hand. Four natural cards of one rank plus the Joker should enable five of a kind. Decide its position relative to a royal, whether the Joker contributes to the material floor or repeat test, and whether it earns binder ownership points too. Target about half of teams naturally finding at least one Joker over the event. A Joker should be a memorable option without deciding the entire competition.

## Ownership, trades and reforging

Prefer captains trading for the team with a shared token budget. An alternative is personal tokens transferable to the captain. Consider distributing more tokens toward the end if useful exchanges are being blocked. Negotiation, alliances and some drama are intentional. Decide what constitutes feeding and whether to publish a trade log.

Aim for about 10% natural Dragon completion toward the end, with 10–25% as the range to explore before trading. Dragon duplicates are mainly trade goods. Track natural pulls, reforges and trades separately. Record both raw completion and completion after reforging without trades.

Personal and team binders currently show the same physical copies in different views. A team transfer keeps earlier cards personal only. While on the same team, trades can still change an individual's holdings and reforging consumes shared copies. Independent competitive inventory remains an open option.

Consider allowing a reforge only if at least one original natural copy of each spent design remains. Decide who must retain it, the player or the team, and whether reserved copies qualify. Three identical inputs would then need four copies in the protected inventory. For a mixed recipe, protect every affected design. Keep the existing single-generation restriction. This safeguard alone does not protect a player's last card from a captain's trade.

## Drop verification roadmap

Aim for automatic plugin tracking, with manual submission as a permanent fallback for mobile and missed drops. Let submitters fill in the details. Explore OCR later to reduce typing. Investigate matching Adventurer's Log entries against the character, item and approximate screenshot time for provisional approval. Verify coverage, time precision, delays, duplicate handling and mobile support with real examples first. Send uncertain matches to reviewers and prevent a plugin report and a screenshot from awarding the same drop twice. Define a review grace period and how late approvals affect hand deadlines and final standings.

## Balance review and tests to run

These are estimates and suggested experiments. No new odds or scoring rules have been adopted.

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
