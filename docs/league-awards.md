# Stage 1 · One drop, two independent packs

**Approved for new events.** The [rules](../backend/league_awards.py) and [synthetic example](../tests/fixtures/league-awards.json) define the initial award before trading and reforging. New events created with `dual: true` use paired receipts in separate databases. The default API mode remains shared for compatibility. Existing events keep their original receipts and rules.

## What an organiser should expect

A qualifying drop produces one frozen list of designs, including any duplicates. The personal and team packs use the same list in the same order. Their pack IDs and copy IDs differ. Each slot traces to its pack, the shared source and drop ID, the verified player, event, rules version, UTC earn time and approval time. The team gets automatic credit as soon as the award is eligible. Opening a personal pack never rolls again or credits the team a second time.

| Situation | Personal inventory | Competitive inventory |
| --- | --- | --- |
| Approved while unassigned | Player can open now | Hold credit for first assignment |
| First assignment to Red | Unchanged | Red receives eligible earlier awards automatically |
| Red → Blue | Keep opened and unopened rewards | Earlier contributions leave Red and do not enter Blue |
| A pre-move drop is approved late | Player gets the personal pack | Neither team gets those cards |
| A new drop occurs on Blue | Player controls opening | Blue gets its copies on approval |
| Blue → Red | Personal cards remain | Blue loses the earlier contribution. Returning to Red restores no previous credits |
| A drop is invalidated | Withdraw pending or opened rewards | Withdraw the matching team entitlement. Preserve both receipts for audit |

Use each player's full assignment history within the event. Compare the drop's earn time with the latest transfer, independent of approval and opening delays. For equal timestamps, use server order between the original award and move, matching the current transfer convention. Never change that order on retry. The fixture uses step positions to represent this order. A pre-move drop reported within the same timestamp precision as the transfer may be indistinguishable from a later one.

Captains spend shared team tokens and reforge competitive copies. Players can independently reforge their own personal copies for fun. Neither action changes the other inventory. Stage 5 must still define how a correction or move affects already traded or consumed team copies.

## How to verify

Run `python -m unittest backend.test_league_awards`. Each step's expected result is the next step's starting state. The four lists hold pending personal pack IDs, opened personal copy IDs, Red copy IDs and Blue copy IDs. For example, drop d1 awards two copies of the same design. Red receives t1/0 and t1/1 while p1 is still unopened. Opening p1 reveals p1/0 and p1/1. Neither ID is shared with Red.

Run `python -m unittest backend.test_paired` for the persistent timeline, concurrent approval and opening, failure between writes, restart and restore checks.

## Delivery and recovery

Schema 16 adds an immutable draw record and a pending delivery flag to the personal database. Approval commits these together with the original pack. Team receipts and separate physical copies live in the adjacent `.teams` SQLite database. Unassigned and retired receipts never count as playable holdings. A reversal preserves the receipt. Each write retries pending deliveries, and restarting the server reconciles the team store. Pending work makes the pilot health check return 503. Check the original submission after a timeout before trying again.

Back up before upgrading. Keep both database files private. The backup and restore commands publish the primary file and its `.teams` companion for paired events. The companion is built from the same frozen approvals, assignments and corrections as the main snapshot. Run `verify-db` to check both. Evidence and registration files still need their own backups. Before enabling independent trades and spending in stage 5, extend recovery to preserve those future operations too.

## Website filter available now

Select an event in **Events**, then choose **My binder → This event**. The binder shows currently held copies earned from the event start inclusive to its end exclusive, even if a pack was opened later. **All events** restores the whole personal collection. The filter affects the display, duplicate history and counts only. It never rewrites older collections.

## Encounter draws for paired events

New paired events save a copy of the [encounters-v1 table](../backend/encounter_rules.json) at creation. Previously issued receipts and existing shared leagues keep their rules. These are rehearsal settings. Every standard roll draws a rank from the boss pool, one of four suits and one of five weighted materials. Extra cards stay in that pool. Mapped fixture rewards retain their fixed catalogue design.

- The low pool includes Ace as 1, represented by 14 in poker. AoD spans 7 through Jack. Zamorak and Amascut overlap on Queen, with Amascut supplying King. Croesus can roll any rank and has a 5% chance of an additional card.
- Amascut, AoD and Raids (Beastmaster Durzag and Yakamaru together) take turns in 24-hour windows from the UTC event start. The spotlight replaces ordinary material weights. The original drop timestamp selects the window, including on delayed approval.
- Amascut, AoD and Zamorak have one provisional 0.5% bonus Prismatic roll per qualifying drop. Spotlight boosts do not multiply this chance. Binder completion bonuses remain off.
- Run `python -m backend.simulate_league --paired --seed 1 --spread 0 --no-trading` to sample these draws. The simulation counts the team pack once and spaces drops evenly within each round. Its poker and trade models still use the older experimental rules.
