# Two-week pack calibration

This historical model predates [discovery draws](league-awards.md#encounter-draws-for-paired-events). It simulates [encounters-v2](../backend/encounter_rules.json) when the field averages around 100 qualifying drops per team per day. At that volume the model predicts **17.2% natural Dragon fill** and **49.9% of teams finding a Prismatic**. Existing competitions keep their frozen rolls and pack rules, including the [original guaranteed second card](../backend/encounter_rules_v1.json).

## What the bingo measured

The previous event lasted 14 days with seven players per team. In scoreboard order, the 13 teams recorded 155, 147, 148, 192, 179, 194, 194, 166, 73, 137, 167, 157 and 195 credits out of 196. Four teams were within three credits of the leader. A completed requirement stopped counting repeats. Neither the raw number of eligible drops nor the hourly effort per encounter is available.

The main scenario scales these credits proportionally to a field mean of 1,400 packs per team, giving 631–1,687. The 15-team scenario adds two median profiles and rescales. This treats performance as a proxy for volume and probably compresses activity differences among leaders. Drops are spread evenly across days. One drop contributes one team pack. The matching personal pack adds nothing to team supply.

The [boss weights](../backend/bingo_balance.py) approximate visible Team 4 requirements. They are a proxy for where players went. They do not measure uncapped farming. The model splits the elite dungeon rows among representative bosses, omits Legiones and the unsupported harpoon/bow tile, and normalises 162 weights. Of these, 13 are Joker-eligible. Each team samples the same mix independently. The main scenario assumes no extra turnout during spotlights.

## Pack rules for new competitions

Percentages are per standard card. Additional standard cards repeat the encounter's rank pool and use an independent suit and material roll.

| Encounter pool | Bronze | Steel | Mithril | Rune | Dragon | Second standard card |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Low | 63% | 26% | 9.15% | 1.4% | 0.45% | Croesus only, 5% |
| Mid | 42% | 35% | 20.55% | 1.8% | 0.65% | None |
| High | 30% | 35% | 31.5% | 2.5% | 1% | 25% |
| Spotlight | 20% | 31% | 44% | 3.5% | 1.5% | 25% |

Amascut, AoD and Zamorak get one extra **0.625% Prismatic chance per drop** (1 in 160). The second standard card cannot trigger a second Joker roll. Spotlight rotation and rank restrictions are unchanged. The event-wide target is about half of teams finding at least one, so repeats and teams with none are both expected.

## What changes if the activity estimate is wrong?

These are exact model expectations. For each rank and suit the calculation multiplies the probability of missing that slot across all packs, including optional second rolls. It averages the resulting coverage across teams. The final column solves for the Joker rate that would give 50% coverage with the same boss mix.

| Mean team drops per day | Natural Dragon fill | Teams with a Joker | Joker rate needed per eligible drop |
| --- | ---: | ---: | ---: |
| Only the recorded credits, about 12 | 2.3% | 7.8% | 5.41% |
| 50 | 9.4% | 29.4% | 1.25% |
| 75 | 13.4% | 40.6% | 0.835% |
| 100 | 17.2% | 49.9% | 0.626% |
| 125 | 20.6% | 57.7% | 0.501% |
| 150 | 23.8% | 64.3% | 0.417% |

At 100/day, halving or doubling the relative weight of high encounters gives 33.6% or 65.1% Joker coverage. Doubling just the active spotlight bosses gives 54.9%. Avoiding each active spotlight gives 44.0%. As a separate stress test, weighting each team's access to high encounters by its completed tiles divided by the field mean gives 17.1% Dragon fill and 49.4% Joker coverage. Tile counts cannot establish actual boss access.

Before publishing a scored event, record uncapped qualifying drops by boss and team over representative days including a weekend. Check the Joker-eligible fraction and team volume together. A universal 1-in-160 roll depends on both. At the planned volume the slowest profile has only a 27% Joker chance, compared with 57% for the busiest.

## Simulation results

The [reproducible run](bingo-results.json) uses 250 events per scenario, 1,250 events and 16,750 team outcomes in total. The server draw function supplies every pack. The first two columns below use the same 13-team activity profile at a mean of 100 drops a day.

| Team metric over 14 days | Original | New | New, 15 teams |
| --- | ---: | ---: | ---: |
| Cards drawn | 1,828 | 1,510 | 1,510 |
| Natural Rune copies | 171.1 | 28.8 | 28.9 |
| Natural Dragon copies | 12.70 | 10.66 | 10.69 |
| Unique natural Dragon slots | 9.57 | 8.91 | 8.96 |
| Natural Dragon slots, 10th to 90th percentile | 6–13 | 5–13 | 5–13 |
| Teams with 6–13 natural Dragon slots | 83.8% | 81.1% | 82.0% |
| Teams with at least one natural Joker | 42.7% | 49.6% | 51.0% |
| Dragon cards made from spare Runes | 42.95 | 1.81 | 1.80 |
| Unique Dragon slots after upgrades alone | 19.88 | 10.19 | 10.23 |
| Unique Dragon slots after Dragon-only exchanges alone | 11.22 | 10.12 | 10.20 |
| Unique Dragon slots after open exchanges alone | 12.06 | 10.59 | 10.64 |
| Unique Dragon slots after upgrades then open exchanges | 21.49 | 12.21 | 12.27 |

**The main problem was Rune supply.** The original direct Dragon rate already met the natural target. But pooling Rune copies let captains manufacture about 43 Dragons, many concentrated in the same ranks. The new rules leave a larger role for trades. They also reduce the number of spare natural Dragons from 3.14 to 1.75 per team. In the 13-team run the four busiest teams averaged 10.4 natural slots. The average across all teams after both actions was 23.5% of the Dragon binder. At 150 drops per day that rises to 35.1%.

Each strategy starts from the same natural inventory at the end of day 14, before close. Captains protect one natural copy of every design, use all possible matching triples, then spend mixed fives. Outputs cannot be reforged. The market matches mutual surplus, prioritises the highest material, charges both teams and excludes Jokers. The open market permits exchanges across materials. This is a cooperative scenario with no hand reservations, negotiation costs, feeding or speculative trades. Last-copy spending is legal in the game and could yield more upgrades.

## Remaining gameplay risks

- **Token supply.** Teams used 1.21 exchanges on average in the Dragon-only market and 11.73 in the open market before reforging, against 28 available tokens. Measure real offers before adding more tokens.
- **Late duplicates.** On days 10–14, 3.1% of packs added at least one new design directly. The natural average finish was 97.2% Bronze, 93.7% Steel, 85.5% Mithril, 36.9% Rune and 17.1% Dragon. A duplicate may still help a recipe or a teammate's trade. This run measures direct discoveries separately.
- **Hand rarity.** Before trades or upgrades, 99.8% could assemble a natural royal flush by the end, 59.8% could do it with Mithril or better throughout, and 0.46% with Rune or better. No Joker substitutions were counted. Material matters much more than simply having a royal.
- **Scoring.** The mean first-to-fourth gap was 6.7 distinct standard slots before trading. This is an unweighted collection count. Stage 6 still needs to test whether five hands can change a close podium without overwhelming binder play.

## Reproduce

Run `python -m backend.bingo_balance --runs 250 --seed 329` from the repository root with Python 3.12. The JSON arrays under `expected` and the sensitivity scenarios list Bronze, Steel, Mithril, Rune and Dragon fill followed by Joker ownership, all as fractions. In `simulated`, tier and royal indices start at Bronze (0) and end at Dragon (4). The archived baseline is for comparison only.
