# Experimental team league

This page describes the shared-copy rehearsal. For new two-pack competitions, see [captain controls, shared tokens and independent upgrades](league-awards.md).

See the [proposed binder scoring, encounter rewards and poker changes](league-design.md) for the next design iteration.

This branch is for a rehearsal using a separate database. Starting the branch migrates the database to schema 15. Keep a backup before trying it. Older servers reject newer schemas. League play is off until enabled separately for a web event.

## Try the economy first

Run these commands from the repository root with Python 3.12.

```sh
python -m backend.simulate_league --seed 1 --runs 100 --spread 0
python -m backend.simulate_league --seed 1 --runs 10 --no-trading
python -m backend.simulate_league --preferences '{"amascut":1,"croesus":2,"king-black-dragon":20}'
```

The default experiment runs 15 teams for 14 days. Each team averages 100 packs per day. Activity is the average of `--size` independent uniform player factors, centred on 1 with half-width `--spread`. The baseline uses 7 players per team, so adjust it for the clan. Supply a modified copy of [economy.json](../backend/economy.json) via `--rules` to try other reward tables, round lengths and token allowances. Boss weights refer to qualifying drops, not kills. Omitted bosses in a supplied preference map get zero weight.

The simulator shares the server draw, evaluation and placement code. Once per round it tries one mutually useful duplicate exchange per team pair in random order, subject to available tokens. It samples hands and also checks sets and suited sequences. Aggressive picks the strongest candidate, conservative the median, mixed alternates those policies across teams. This is a deliberately simplified model. No candidate means the search failed to find a play, not proof of a forced miss. Category indices run from 0 (high card) to 9 (royal). Completion includes all 280 designs. Correlation is undefined with identical activity.

**Baseline warning.** With seed 1, 100 runs, zero spread and equally frequent bosses, 21,000 packs generated about 45,444 cards per event. Mean team completion was 97.5%. All designs appeared in all runs. Scarcity is weak under these assumptions. Recheck using actual drop volumes before deciding prizes or reward rates.

## Rehearse on the website

1. Follow [server setup](../backend/README.md) with a fresh database. Use the existing Discord sign-in, verified characters, competition organiser, event registration and team assignment flow.
2. Select the event and open **League** as an organiser. Review the JSON and confirm activation once. The server stores that event's rules. To test a different configuration use another event.
3. In **Organiser controls**, grant one or more captains per team. They have equal authority to submit and exchange any eligible team member's copies. There is no separate owner consent step. Agree this with testers first.
4. Use [manual evidence](drop-review.md) for a configured boss. Approve a claim and open its pack. Only newly issued standard rewards for listed encounters enter the league. Old cards, mapped packs, unlisted bosses and the pilot dispenser remain outside it. A stack still earns one pack. No live tracker is added.
5. Search team inventory, select up to five cards and check the server preview. Submit, edit or withdraw before the deadline. The other teams cannot view pending selections. Organisers without a team can inspect pending hands. Refresh after a deadline for results.
6. Offer one unreserved card for a specific design. The other captain chooses the matching physical copy. The proposal reserves the seller's token and card. Cancellation, rejection and expiry release both. Acceptance charges one token per team and uses the existing swap ledger. Tokens accrue at event start and each subsequent 24-hour boundary. No login is required.
7. League views and hand previews are read-only. They show projected scores, cooldowns and expired offers immediately. Successful changes to the league and the scheduler save settlement and remove invalid pending hands. To persist results even when nobody takes an action, schedule `python -m backend.settle_league /path/to/rehearsal.sqlite` every minute. It uses the server clock and requires an existing competition admin. Repeated runs do not award extra points.

## Reforging

During a live round, open **League → Reforge my cards**. Every assigned player can use their own copies, including natural copies acquired in a trade. Captain permissions do not extend to consuming teammates’ cards.

| Recipe | Ingredients | Result |
| --- | --- | --- |
| Targeted | Three natural copies of one design | The same rank and suit one material higher |
| Random | Five natural cards of one material | One uniformly random design from the next material |

The progression is Bronze → Steel → Mithril → Rune → Dragon. Dragon and Prismatic cannot be ingredients. Pending poker hands, open trade reservations and cooldowns block the relevant copies. Only this event’s league cards are eligible.

Check the copy IDs before confirming. Even your last copy can be spent. Reforging permanently removes those copies from active binders and standings. Each output gets a new ID, a visible reforged label and a permanent restriction against both recipes. It counts toward collections and works in poker and trading. A requested design may be delivered as a reforged copy.

The organiser's card inspector links the output to the original ingredients. Reopening an old pack retrieves its original receipt without restoring spent cards. Reversing an ingredient award invalidates its output, unwinds trades involving that output and releases surviving ingredients. Settled poker points still require manual review.

Run `python -m backend.simulate_league --reforge --seed 1 --spread 0` to try the optional simulation policy. It randomly assigns packs within each team, trades first, then keeps one eligible natural copy per player per design and spends remaining copies on targeted recipes before random recipes. The material and card totals describe pack draws. The targeted and random counts describe completed upgrades per event. This is a high-use scenario, not a forecast of player behaviour.

## Rules under evaluation

Each boss row contains guaranteed rank (2–14), ordinary card count, minimum tier (0 Bronze through 4 Dragon), five relative weights from Bronze to Dragon, bonus Joker probability and optionally an integer count multiplier. The first card has the target rank with a random suit. Additional cards have random ranks and suits. Material weights below the floor are ignored. One bonus roll per qualifying drop can add a Prismatic Joker. Amascut starts at 10% and Croesus at 3%. These are example mappings using 13 existing catalogue encounters. The guaranteed rank does not change the original illustration or encounter title. Giant Mole has no current catalogue entry.

Rounds last 72 hours with a shortened final round. The default permits mixed materials and at most one Joker. A Joker represents the strongest legal missing face. Duplicate rank and suit combinations are excluded. Partial hands can score groups, while straights and flushes require five cards. Aces can play low in the wheel.

The permanent floor compares category and poker tie-breakers. Set `exact` to false for category-only floors. Equal scores require a strict improvement in every sorted material position, even across different suits. A Prismatic already occupies the highest tier. Missing a round preserves the floor. Copies cool down for one subsequent round by default, including after a trade. Enable `onePerMaterial` to restrict each hand to one card per tier.

First place earns the number of active teams, descending by one per place. Ties split occupied positions. Missing teams get zero. `points` scales poker results and `collectionPoints` adds points per currently held unique league design. The default weights are 1 and 0. Existing collection hiscores remain separate.

## Rehearsal limits

Team moves, disqualifications, captain changes and award reversals settle closed rounds before changing eligibility. The first team assignment includes existing event cards. After a transfer, earlier holdings stay personal even on a return to the same team. Only packs earned and trades received since the latest move count for team binders, scores, poker, trading and reforging. Opening an old pack or verifying an earlier drop after the move does not change its earn time. A team move ends the player’s captain appointment, even if they later return. A change during an open round can invalidate a pending hand. Existing moderation can unwind ownership, but settled results and spent tokens are not automatically recalculated after corrections. There is no prize payout, final appeal workflow or frozen collection snapshot. The prototype scans league inventory during decisions. Measure with concurrent players before hosting a full event.

```sh
python -m unittest backend.test_league
python -m unittest discover -s backend -p 'test_*.py'
node --test tests/*.test.cjs
```
