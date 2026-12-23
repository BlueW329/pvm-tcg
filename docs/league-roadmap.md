# Clan league build order and decisions

**Start with one verified drop and two independent packs.** Prove that a captain can change team inventory without touching the player's collection. Every competitive feature depends on knowing exactly which cards the team owns.

This plan covers the [two-week league design](league-design.md). The [collection MVP](roadmap.md) documents the shared-copy baseline. The [playable rehearsal](league.md) already has signups, manual approvals, transfers, trades, reforging, poker and settlement. Reuse those flows while replacing their shared ownership assumptions. **Stages 1–5 complete for rehearsal. Next up is stage 6, binder and hand scoring.**

## Dependency map

Arrows mean the earlier stage must pass its exit test before the next stage can be accepted. The numbers also give a suggested order for one developer.

```mermaid
flowchart TD
    A["1 · Define the award and roster rules"] --> B["2 · Issue and recover two packs"]
    A --> C["3 · Define boss rewards and spotlights"]
    B --> D["4 · Show independent binders and team transfers"]
    D --> E["5 · Move trading and reforging to team inventory"]
    C --> D
    E --> F["6 · Score binders and hands"]
    F --> G["7 · Settle rounds and close the event"]
    F --> H["8 · Simulate and tune the economy"]
    G --> I["9 · Rehearse on the host"]
    H --> I
```

**First playable milestone:** stages 1–4 with manual approvals, fixed test odds and separate binders. Keep the existing shared-copy league available for comparison on separate rehearsal data. The [two-pack rehearsal guide](league-awards.md) covers team exchanges, independent upgrades and unscored hand reservations.

## Decisions that unblock work

The agreed direction is two databases, one personal pack and one team pack per qualifying drop, binder-first scoring, overlapping hand ranges, a maximum of one Joker and group-only spotlights. Approved decisions are recorded below. Remaining proposals need a decision before their dependent stage.

| Decide before | Question | Decision or proposal | Why it matters |
| --- | --- | --- | --- |
| 2 | Do both packs contain the same designs? | **Approved.** Roll once at award time and store the result. Give each pack and copy its own ID. | A retry must reproduce both receipts. This also decides whether a team bonus changes a personal pull. |
| 2 | Who opens the team pack? | **Approved.** Credit the team automatically. Let the player reveal their personal pack whenever they like. | An offline member cannot hold up a submission. This defines when cards count at deadlines. |
| 2 | Which roster receives a delayed award? | **Approved.** Use the drop's UTC earn time. Hold an unassigned player's team entitlement until first assignment. After a transfer, earlier drops stay personal only, even when approved later. | A late approval must never credit the new team for an old drop. |
| 2 | How do existing events migrate? | **Approved.** Start new rules on a fresh event. Preserve existing receipts and keep old events readable under their original rules. | Avoid retroactive duplicate packs, rerolls and changes to prior results. |
| 3 | Can a bonus draw bypass a boss's ranks? | Keep ordinary and bonus draws in the encounter pool. Define Croesus separately. Resolve Ace, AoD and Amascut overlap before freezing a table. | An unrestricted bonus can remove the need to target bosses. |
| 4–5 | What happens after a contributor moves or a drop is reversed? | Track the source of each team copy. Remove ineligible contributions, release reservations and trace dependent swaps and reforges. Preview the impact before committing. | Rehearsal policy returns valid payments and refunds one shared token per team per reversed trade. A valid transfer preserves the personal pack. An invalid drop requires correction in both stores. |
| 5 | Who can spend copies? | **Approved.** Captains trade with shared tokens and reforge team copies. Players independently reforge personal copies. Last-copy protection is off for rehearsal. | Trading, forging and hand submission must agree on available copies. |
| 6 | Which holdings score and how does play affect them? | Score distinct currently held team designs. Start with cooldowns that preserve binder credit. Test permanent greying and consumption separately. | Permanent discovery credit can reward circulating one card. Consumption can make passing more profitable than playing. |
| 6 | How does a hand affect standings and the next legal hand? | Trial overlapping material bands for round ranking, with a small placement bonus added to binder points. Compare direct points in simulation. Define the floor, repeats, partial hands and ties explicitly. | A bonus for five of a kind does not by itself change which hands are legal next round. |
| 7 | When is a result final? | Publish UTC submission, review and appeal cutoffs. Settle from a recorded snapshot after review. Require an audited correction to change a final result. | Decide how a late approval can affect a submitted hand before the first live round. |

## Build stages and exit tests

### 1 · Define the award and roster rules

**Complete for the rules and fixture.** See the [organiser guide](league-awards.md), [two-team timeline](../tests/fixtures/league-awards.json) and [executable checks](../backend/test_league_awards.py). The original [single-drop fixture](../tests/fixtures/collection.json) remains intact. My binder also offers an event-only filter for existing collections.

**Exit check passed.** The example records exact holdings after each action, including first assignment, delayed approval, automatic credit, personal opening, return moves and reversals. The [SQLite tests](../backend/test_paired.py) repeat the timeline with both stores and check the API responses.

### 2 · Issue and recover two packs

**Needs 1.** Start with fixed designs. Reuse [claim approval](../backend/claims.py) and [collection receipts](../backend/collection.py). Persist the award decision with a durable record of outstanding work. Make each database accept a given source and destination once. Surface incomplete deliveries for retry. Keep an incomplete award out of competitive scoring. Extend [recovery checks](../backend/recovery.py) to reconcile paired backups.

**Exit check passed.** Concurrent approvals, a crash between writes, repeated opens and a restart all produce exactly one pair of receipts. The restore tests cover interrupted delivery and repeated reversal while preserving unrelated cards.

### 3 · Define boss rewards and spotlights

**Needs 1. Can run alongside 2.** Build a versioned encounter table and a shared draw function for the server and simulator in [economy.py](../backend/economy.py). Use provisional weights. Cover rank pools, suits, material, rare Prismatic rolls, Croesus and group-only rotations such as Amascut, AoD and possibly Raids. Select the spotlight by earn time. Leave binder-dependent bonuses disabled until stage 6 defines completion.

**Exit check passed.** Tests show every intended slot is reachable, restricted ranks stay restricted and the same drop keeps its original outcome across a spotlight boundary and a retry. Preserve permanent catalogue IDs.

### 4 · Show independent binders and team transfers

**Needs 2 and 3.** Use [signup answers and assignments](../backend/events.py) to form teams. Connect personal and team pages, basic collection counts, recent pulls, the inspector and moderation to the correct store. Preserve the [transfer cutoff](../backend/team_cards.py) and end a moved captain's grant.

**Exit check passed.** Two signed-in players see the correct binders after a reload. Moving A → B → A never restores old team contributions. Delayed approval, unopened packs, first assignment and same-second transfers agree across the binder, standings and audit. Personal collections survive every valid move.

### 5 · Move trading and reforging to team inventory

**Needs 4.** Adapt [league actions](../backend/league.py) and [reforging](../backend/reforge.py). First enforce one reservation per copy across pending hands, offers and recipes. Then enable exchanges, followed by single-generation upgrades. Record the original inputs, team and recipient for each operation. Apply the same correction rules to transfers, bans and verifier revocations.

**Exit check passed.** The [team action tests](../backend/test_team_actions.py) race three competing actions, check shared tokens and expiry, move a contributor after a trade, and reverse a traded upgrade through its ingredient. They also cover bans, verifier revocations, independent personal cards and interrupted exchange recovery. The [browser rehearsal](../tests/browser_check.py) appoints a captain, upgrades team copies and exchanges the result between teams.

### 6 · Score binders and hands

**Needs 5, including the reward rules from 3.** Build binder scoring first, then one hand evaluator shared by preview, submission and simulation. The lowest ordinary material selects the band. Support one Joker and five of a kind. Show the player the score, cost and next-round restriction before confirmation. If testing completion bonuses, specify whether each milestone fires once and which future draws it affects.

**Pass when** a strong Bronze hand can beat a weak Steel hand. A Bronze five of a kind has a documented legal follow-up. Preview and actual scoring agree. A traded slot cannot repeatedly trigger a completion bonus. Recalculate standings from recorded actions and get identical totals.

### 7 · Settle rounds and close the event

**Needs 6.** Reuse [scheduled settlement](../backend/settle_league.py). Cover days 3, 6, 9, 12 and 14, including the shortened last round. Freeze final inventories, scores, rule version and outstanding decisions. Export a breakdown by team, binder and round.

**Pass when** read-only refreshes, missed scheduler runs and repeated settlement leave the same results. Rehearse a last-minute screenshot, a delayed decision, a captain change and an appeal. A restart or late pack reveal cannot silently change the published winners.

### 8 · Simulate and tune the economy

**Needs 6. Can run alongside 7.** Extend the [simulator](../backend/simulate_league.py) with the actual eligibility and scoring rules. Use the [balance checklist](league-balance.md). Compare 13 and 15 teams, seven players each, uneven schedules, different boss access and missed spotlights. Treat 100 drops per team per day as a scenario. Record seeds and rule versions.

**Pass when** the organiser can compare late useful pulls, natural versus forged Dragon fill, Joker coverage, trade shortages, skipped hands and podium changes with and without poker. Choose provisional odds and weights for the closed beta. Revisit them with uncapped pilot data.

### 9 · Rehearse on the host

**Needs 7 and 8 for a full rehearsal.** Follow the [deployment guide](../deploy/README.md). Run a short invite-only event with real Discord sign-in, a phone upload, a team move, exchanges, settlement and a restore. Disable test pack claims for scored events. Load-test simultaneous approvals and binder refreshes near a deadline. At 15 teams × 100 drops × 14 days, expect 21,000 source drops and 42,000 pack receipts.

**Ready for a clan event when** both databases, evidence and registration exports restore consistently, totals match the published breakdown, the review queue clears within the agreed window and the host handles the measured peak. If manual review cannot keep up, reduce the pilot size or add reliable ingestion before expanding.

## Work that can proceed independently

- Draft signup questions and check overlapping group availability now. Use the existing private export and manual assignment flow.
- Test hosting, Discord, evidence storage and monitoring with the current pilot. Rehearse restoring both databases before the event.
- Investigate plugin and Adventurer's Log coverage separately. Feed future sources through the same verified-drop decision. Keep mobile screenshot review available. OCR can wait.
- Leave final odds, bonus multipliers, token curves and bulk artwork off the critical path to the first playable milestone.
