# Clan league balance checklist

See the [bingo-based pack calibration](bingo-simulation.md) for the current two-pack defaults and sensitivity to actual drop volume.

Use this after the [two-pack gameplay loop](league-design.md) works. All numerical examples below are experiments. Keep live tuning and encounter assignments private. The [playable prototype](league.md) uses different scoring and inventory rules.

## What the previous bingo tells us

The 14-day, seven-player format produced a close finish among the leaders. Four of 13 teams reached 192–195 of 196 credited requirements. The median was 166. Two teams at 194 credits finished different numbers of tiles, 29 and 30. A small difference in which slots players fill can matter even when their totals match.

Use those patterns to test a close finish and an uneven field. A capped board cannot reveal how many repeats players earned after completing a requirement. Keep 100 qualifying drops per team per day as a scenario until a trial records uncapped drops by encounter. Include a 13-team rehearsal as well as the planned 15-team simulation.

## Decisions to test

| Area | Open choice | What to measure |
| --- | --- | --- |
| Binder score | Points per distinct slot, material weights, completed binder bonuses, Joker ownership, current holdings versus discovery credit | Compare leader gaps before and after each bonus. Check whether trading one rare card around creates permanent credit for several teams. |
| Hand score | Bronze 2–25, Steel 15–45, Mithril 30–55 as examples. Set Rune and Dragon ranges, partial hand rules and tie-breakers. | Compare strong Bronze against weak Steel and a single Dragon against a full hand. Test direct points and placement separately. |
| Poker influence | How much should five rounds change the leaderboard? | Replay the same drops with and without poker. Count podium changes, ties and large binder deficits overturned. Compare gaps among leaders with the point spread from hands. |
| Joker | One per hand, five of a kind, possible 2× bonus. Decide the reference score and repeat rules. | Try a Bronze five of a kind in round one, then a stronger material in round two. Check that the Joker does not permanently block legal play. Track the advantage from owning one. |
| Card use | Temporary cooldown, permanent greyed-out status retaining binder credit, or consumption | Track legal next hands, lost slots and skipped submissions. If spending a card loses more binder points than playing earns, passing may be best. |
| Progression | Completing a lower binder could favour missing higher-tier slots, increase higher-tier odds, or award multiples or bonus cards. | Compare each option with no bonus. Check whether early leaders pull further ahead, whether the same completion can trigger twice after a trade, and whether targeting removes demand for trades. |
| Encounter supply | Test the [three-card design](league-design.md#encounter-rewards-and-spotlights), restricted pools and exceptional draws. | Check that every intended slot is reachable. Compare returns per player-hour for AFK, mixed and high-end groups. |
| Group spotlights | Test a daily group rotation with a guaranteed promoted fourth card. | Compare teams with similar signup coverage but different time zones. Repeat with one missed spotlight. |
| Dragon and reforging | Aim for roughly 10–25% natural Dragon fill. Test scarcity before changing recipes. | Count natural, forged and traded Dragons separately. Compare individual and pooled recipe availability, especially five mixed Rune cards. |
| Exchange | Shared captain budget, possible extra late tokens, and rules for collusion | Compare useful offers blocked by token limits with offers lacking a willing counterparty. Keep room for negotiation. |
| Final standings | Pack-opening deadline, review grace period, corrections and score freeze | Rehearse a last-minute drop, delayed approval and a reversal after the final hand. |

## Signals to collect during a pilot

- Count qualifying drops by boss and day, including duplicates. Keep personal and team pack counts separate.
- On days 10–14, count packs that add a slot, enable a reforge, meet a trade request or improve a legal hand. Count each useful pack once per inventory.
- Compare teams with similar activity and different boss coverage using the [signup workflow](league-design.md#team-composition-from-signups). Record whether each team could actually assemble its group during spotlights.
- Review [Dragon and Joker estimates](league-design.md#reference-calculations) against observed draws before setting release odds.
