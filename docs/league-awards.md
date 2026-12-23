# One drop, two independent packs

**Approved for new events.** The [rules](../backend/league_awards.py) and [synthetic example](../tests/fixtures/league-awards.json) define the initial award before trading and reforging. New events created with `dual: true` use paired receipts in separate databases. The default API mode remains shared for compatibility. Existing events keep their original receipts and rules.

## Start a rehearsal

1. Choose **Events → Create competition**. The website defaults to **Two packs**. Select **Shared copies** only for an older league rehearsal. The inventory model is fixed at publication.
2. Add signup questions about availability and boss access. Under **Manage teams**, select a player to see their private answers and assign a team. Only competition admins can see the full roster responses.
3. During the event, check the spotlight in the event bar. Submit a drop through **Drops** and have another authorised reviewer approve it. Practice pack claims are disabled for this mode.
4. Check **Team binder** and team standings before opening the personal pack. Recent pulls show eligible team credits. Personal standings count opened cards. The team can see the matching designs before the player reveals them.
5. In award review, search by either pack or copy ID. Reversal applies to the whole award. An inactive team copy remains available for audit.
6. Open **League → Organiser controls** to appoint captains after assigning teams. Use **League → Exchange** and **Reforge team cards** to rehearse with the pooled inventory. Each registered player can choose **Reforge my cards** independently.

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

Captains spend shared team tokens and reforge competitive copies. Players can independently reforge their own personal copies for fun. Neither action changes the other inventory. The following correction policy applies during rehearsal.

## Trading and upgrades in two-pack events

- **Token budget.** Each team gets two shared tokens at event start and two more each 24 hours. Unspent tokens carry forward. The offer reserves the outgoing copy and one token. Acceptance exchanges the two specified copies and spends one token per team. Cancellation, rejection and expiry release the reservation once. An offer expires at the next 72-hour round boundary or event end, whichever comes first.
- **Captains.** Any current captain can manage their team’s offers. Removing a grant cancels the departing captain’s open offers and practice hand. A captain who changes teams needs a new grant. Completed exchanges belong to the team.
- **Upgrades.** Spend three identical natural copies to keep rank and suit, or five natural copies of one material for a random face. Both recipes move up one tier. Bronze through Rune are eligible. A team can trade or reserve a reforged copy. Neither inventory can upgrade it again. Last copies are spendable in this rehearsal. The confirmation lists all selected inputs.
- **Reservations.** A submitted practice hand reserves its physical copies until replacement, withdrawal or round close. The hand preview uses the existing experimental evaluator. Practice hands award no points. Only one of an offer, a hand or an upgrade can claim the same available copy. The server validates current ownership and reservations inside the write transaction.
- **Corrections.** A move removes the contributor’s earlier competitive copies. An invalid award removes both sets of copies. Follow affected team copies through later actions in order. Undo each affected exchange, return valid payments and refund one token to each team. Undo a dependent upgrade, release surviving ingredients and unwind any later exchange of its output. Release affected offers and hands. Independent actions stand. The same rules apply to bans and bulk revocations of verifier approvals. Review the impact in the confirmation and inspect team trades and upgrades in **Competition audit**.

For example, Red upgrades three matching cards and trades the output for Blue’s Dragon. If an ingredient is revoked, Blue gets the Dragon back, Red keeps the two valid ingredients and both teams recover their tokens. If the contributor simply moves, their earlier personal cards and valid personal upgrades stay with them.

These token amounts and correction rules are rehearsal defaults. The material bands, binder points, poker scoring and final settlement remain later roadmap work.

## How to verify

Run `python -m unittest backend.test_league_awards`. Each step's expected result is the next step's starting state. The four lists hold pending personal pack IDs, opened personal copy IDs, Red copy IDs and Blue copy IDs. For example, drop d1 awards two copies of the same design. Red receives t1/0 and t1/1 while p1 is still unopened. Opening p1 reveals p1/0 and p1/1. Neither ID is shared with Red.

Run `python -m unittest backend.test_team_actions` for exchanges, concurrent reservations, shared budgets, upgrades, corrections and recovery.

Run `python -m unittest backend.test_paired` for the persistent timeline, concurrent approval and opening, failure between writes, restart and restore checks.

## Delivery and recovery

Schema 16 adds an immutable draw record and a pending delivery flag to the personal database. Approval commits these together with the original pack. Team receipts and separate physical copies live in the adjacent `.teams` SQLite database. Unassigned and retired receipts never count as playable holdings. A reversal preserves the receipt. Each write retries pending deliveries, and restarting the server reconciles the team store. Pending work makes the pilot health check return 503. Check the original submission after a timeout before trying again.

Back up before upgrading. Keep both database files private. The backup and restore commands publish the primary file and its `.teams` companion for paired events. The companion is built from the same frozen approvals, assignments and corrections as the main snapshot. Run `verify-db` to check both. Evidence and registration files still need their own backups. Schema 17 records offers and team actions in the primary transaction and mirrors the resulting ownership and consumed cards in the team database. Existing two-pack events gain the rehearsal controls on upgrade. Shared-copy events keep their original league. Verification replays active spends and compares the resulting balances against the stored positions. Restart after interrupted delivery to reconcile pending work. Schedule `python -m backend.settle_league /path/to/rehearsal.sqlite` to persist expiry during quiet periods. Viewing the league projects expiry without writing.

## Website filter available now

Select an event in **Events**, then choose **My binder → This event**. The binder shows currently held copies earned from the event start inclusive to its end exclusive, even if a pack was opened later. **All events** restores the whole personal collection. The filter affects the display, duplicate history and counts only. It never rewrites older collections.

## Encounter draws for paired events

New paired competitions use `discovery-v1`. Each approved standard drop produces three ordinary cards. On a spotlight a fourth card draws from a separate table and moves up exactly one material. Only a Dragon on that fourth draw makes a Joker. Spotlights last 24 hours from the UTC event start. The calendar and adjustment version use the original drop time. Older events retain their stored versions. Fixed synthetic catalogue fixtures still produce their one mapped design.

### Set up private rules

Keep the file outside the checkout and static site. Only the server account needs read access. Start the server with `PVM_DISCOVERY_RULES` set to its absolute path **before creating the event**. The server validates and snapshots it at creation. A configured but unreadable or invalid file blocks new paired events. Without the variable, new events use public rehearsal settings with the old rank and material tables, three ordinary slots and spotlight promotion. They have no special replacements, overflow or strays. Never use these public settings to run a secret competition.

To generate a **synthetic** starting file from a clean checkout, run this once with the variable unset and a fresh destination outside the web root.

```sh
umask 077
python -c 'from backend.discovery import initial; import json; print(json.dumps(initial(), indent=2))' > "$HOME/rehearsal.json"
export PVM_DISCOVERY_RULES="$HOME/rehearsal.json"
python -m backend.simulate_league --discovery --seed 1 --spread 0 --no-trading
```

The [settings schema and draw engine](../backend/discovery.py) use these conventions.

- Each encounter has a native rank list (2–14, Ace high), a material table and optional eligibility or exception fields. Each five-entry material table contains integer weights from Bronze to Dragon totalling 10,000. The spotlight table holds weights **before** promotion. Rotation is an ordered list of groups of encounter IDs.
- The item list matches trimmed, case-insensitive names or exact IDs. Review the evidence for every claim. An empty list leaves unique eligibility to the verifier. Giant Mole requires an explicit list. Use one claim per distinct qualifying item, including duplicates. A stack counts once. Review matching screenshots before acknowledging them.
- Overflow checks every rank and suit at the final material independently for both the player and eligible team before the pack. Original active awards count even before opening. Trading or reforging cannot unlock new progress. Reversal and transfer change future eligibility without rewriting frozen draws.
- Stray probabilities are fractions per material and choose a uniform rank. An exceptional pool uses decreasing per-pack chances instead. The last chance repeats. Replacement weights cover 2 through Ace in order. At most one ordinary slot becomes a Dragon. Ordinals count approvals by event, contributor and encounter, including misses and later reversals. Neither transfer nor opening resets the count.
- The simulator samples participants uniformly and spaces approved drops evenly. Its natural Dragon and Joker metrics exclude trades and upgrades. Supply `--preferences` with a JSON object of relative qualifying drop frequencies. The older `--paired` option still runs the [v2 calibration](bingo-simulation.md).

### Schedule a change

Edit a copy of the active private file, validate with the simulator, then atomically replace the configured file. Editing it alone only affects future events. An authenticated competition administrator can schedule the new snapshot for one existing discovery event with `POST /api/v1/events/{id}/reward-revisions` and a JSON body such as this one.

```json
{"effective":"2090-01-03T12:00:00Z","reason":"Rehearsal adjustment after day two"}
```

Choose a future UTC second inside the selected event after every previous revision. Rotation, native ranks, overflow flags and item lists stay fixed. The response gives the revision and start time. The server keeps settings, actor, timestamp and reason in the private event database. Revision zero is the creation snapshot. The private draw log records approval order, encounter ordinal, revision, eligible team, completion counts and slot outcomes. Include the databases in private backups. Keep the settings file separately for future event creation and adjustments.
