# Planned drop ingestion

Start with the [persistent collection milestone](../docs/roadmap.md) using synthetic input. Live data integration can wait.

No server, credentials or network calls are needed to run the prototypes. Keep this boundary open until the January Drop Log review.

- Compare [Drop Log](https://mod.io/g/runescape/m/drop-log) with the official [Player Events API](https://developer.runescape.com/platform/modules/adventurers-log/player-events.html). Check actual supported exports before building an importer. Do not rely on direct access to private client storage.
- Test the 20-activity window, log settings, caching, group loot, chest finds and shared dungeon rewards. Compare manual refresh and staggered event checks. A four-hour gap can miss activity even when the API works correctly.
- Proposed intake fields include character ID, original source, source record ID when available, event time in UTC, received time, item, quantity, encounter and evidence status. Preserve legitimate identical drops. Reconcile overlapping records without double credit.
- Require character verification before awarding competitive progress. Treat player-uploaded JSON, CSV and screenshots as unverified. Minimise retained personal data.
- Allocate fragments, card IDs and trades on the server. Keep source records separate from public display exports. Design retry-safe writes and a review path for disputed drops.

## Team event responsibilities after the MVP

See [team events](../docs/team-events.md). Keep the source adapter independent of the reward rules. Persist the lineage from a qualifying personal drop through pack and card copy to team hand and score. Use unique award and round keys to make retries safe. Check roster membership, timing, ownership, trading reservations and played status on the server. Derive the team binder from individual copies. Use the same scoring function for preview and settlement, with rules fixed before signup.
