# Base set and collection rules

See the [two-week league proposal and balance review](league-design.md) for the next experimental rules.
See the [balance checklist](league-balance.md) for open scoring and economy questions.

The [MVP](roadmap.md) covers automatic drop tracking, personal packs and individual and team collections. Each copy is a souvenir of an encounter. Daily poker and competitive play belong to the [later event design](team-events.md).

## Catalogue

[Base set](../data/base-set.json) maps permanent encounter and design IDs to editable labels and metadata. The 280 explicit design keys base-001 through base-280 retain their original identities regardless of JSON order, name or rank. Never renumber or recycle these keys. The five material decks each have 52 slots. Prismatic has 20. Slots and global numbers are lookup fields. A design may link to multiple encounters. For example, base-009 (Araxxi) and base-262 (Araxxor) share the araxxor encounter. Base-275 links both yakamaru and beastmaster-durzag. The suit is thematic.

| Material | Design numbers | Rarity | Conditional chance |
| --- | --- | --- | --- |
| Bronze | 001–052 | Common | 50% |
| Steel | 053–104 | Common | 27% |
| Mithril | 105–156 | Uncommon | 15% |
| Rune | 157–208 | Uncommon | 6% |
| Dragon | 209–260 | Rare | 2% |

The 20 Elder God Jokers, numbered 261/260 through 280/260, have a prismatic finish. A player can reach 260/260 with zero Jokers. Jokers capture familiar PvM disasters, such as the team arguing about who clicked early at Croesus, Torag hammering a player into the ground, or confusion over Het at Amascut. Keep punchlines short enough to read in the inspector.

## Reproducible standard packs

The local prototype draws one of the 260 standard designs per new pack using the material weights above. Each player has a private seed. The source record identifies the pack independently of when it opens or which other packs have opened. The same player, source record, slot and stored rule yield the same design. Duplicate designs remain possible. See [recovery details](../backend/README.md#reproducible-draws).

## Original single-card acquisition proposal

Keep these values as a baseline for simulation. Event rewards now target packs. Pack size, drop thresholds and per-pack probabilities remain open. The weights in the catalogue apply to a standard card draw.

1. A distinct eligible personal drop earns one encounter fragment and an independent 10% chance of one extra Prismatic fragment. Seven regular fragments bank two reveals with one left over.
2. When the player selects Uncover, spend three matching fragments. Eligible pools roll their Joker first at 1 in 10,000. Otherwise use the standard weights above. Resolve a shared dungeon slot using its published pool rules. Final drop mappings and weights need playtesting.
3. Ten Prismatic fragments buy one reveal with a 90% Dragon and 10% Joker split. A uniform choice across all 20 Jokers gives 0.5% per particular Joker. Whether players must first discover the boss is open.
4. Save the outcome and consumed fragments in one transaction. Repeating a request cannot reroll it. A duplicate creates a separate copy and adds no new design credit.

Keep original collector, source, UTC drop and reveal timestamps, event if applicable, set number, flavour text and artwork credit. Store a stable copy ID. Display only verified encounter details. The current editor uses sample text and renders a snapshot. Real ownership, player statistics and event rankings need a separate service.

## Boss spotlights (planned)

Use timed boosts for specific group bosses to help clan members find teammates. The server records when each pack was earned, even while sealed. Future rewards should use the qualifying encounter and the spotlight active at that UTC instant. Players can open packs at their convenience. Spotlight duration, eligible bosses and boosted card weights remain open.

## Clan events after the MVP

Close signup before eligible activity begins. Lock the roster, publish UTC boundaries and take a baseline. Only in-window drops count, including every fragment contributing to a reveal. Keep personal inventory separate from competitive progress.

Trading is available only within the active event between registered participants. Reserve one specific card for one requested card. Settle both transfers atomically or release the reservation on cancellation or expiry. Freeze exchanges at the end, reconcile delayed records and archive standings. Decide whether event exchanges affect permanent ownership before the first event.

No entry fees, wagering, GP exchange or paid card packs. Any proposed prizes would be arranged by the organiser in-game. Clarify random rewards, prizes, external artwork usage and any hosting donations with Jagex before introducing them. No points schedule has been adopted.
