# Local collection server

Run from the repository root with Python 3.12. This is a local development service for the [synthetic example](../tests/fixtures/collection.json). It does not contact RuneScape. The studio and binder demos still work independently.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements-test.txt
python -m unittest -v backend.test_collection
python -m backend.local drop demo-01
python -m backend.local serve
```

On Windows use `py -3.12 -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell. Use [requirements.txt](requirements.txt) for runtime only.

The service listens on 127.0.0.1 port 8001. It prints temporary bearer tokens for player-a and player-b on each start. Both belong to test-team. Use a second terminal and substitute player-a's token and the returned pack ID.

```sh
API=http://127.0.0.1:8001/api/v1
AUTH="Authorization: Bearer REPLACE_TOKEN"
curl -H "$AUTH" "$API/packs"
curl -X POST -H "$AUTH" "$API/packs/REPLACE_PACK_ID/open"
curl -H "$AUTH" "$API/binder"
curl -H "$AUTH" "$API/team/binder"
```

Repeat the open request to retrieve the same result. Try player-b's token to see the shared copy in the team view and an empty personal binder. With the virtual environment active, issue another drop with `python -m backend.local drop demo-02 --character character-b`. Reusing demo-01 for a different character fails because the fixture uses globally unique source IDs.

## API contract

| Method and route under /api/v1 | Result |
| --- | --- |
| GET /packs | Pending packs for the authenticated player, earliest earned first |
| POST /packs/{id}/open | Empty request body. Returns `{pack, copies}` on first open and on retries |
| GET /binder | Personal `{copies, standardDesigns, jokerDesigns}` |
| GET /team/binder | Same shape for current team members combined |

A pack has id, playerId, sourceIds, state, earnedAt and openedAt (UTC or null). A copy has id, packId, designId, ownerId, kind, earnedAt and openedAt. Count inventory with copies.length. Progress counts distinct design IDs by kind. The server derives ownership from the pack recipient and stores no artwork. Missing credentials return 401, missing or unowned packs return 404, and a nonempty open body returns 422.

## Pack timing and future boss spotlights

The backend sets `earnedAt` once from the qualifying drop's `occurredAt` in UTC. The tracker receipt time (`receivedAt`) measures sync delay. Opening sets only `openedAt`. Both binder views read the original earn time from the pack. Clients cannot supply it when opening.

For a future boss spotlight, check the linked encounter and use `start <= earnedAt < end`. A 19:59 drop during a 19:00–20:00 UTC window qualifies even if received at 23:00 and opened tomorrow. A pack earned at 18:59 stays ordinary when opened at 19:30. A drop exactly at 20:00 falls outside the window.

When implementing weighted draws, retain historical schedules and versioned reward rules so later edits cannot change unopened packs. The fixture still always awards Dragon Zuk.

## Persistence and limits

SQLite defaults to `~/.pvm-tcg/local.sqlite` outside the checkout. For a fresh sandbox pass the same `--db PATH` before each subcommand. Startup applies pending migrations and seeds the team. Migration 002 backfills pending and opened packs from their linked drops. A pack without source evidence aborts the upgrade and leaves the original database intact. Startup preserves existing data. The database enforces source and award uniqueness. Pack opening commits its timestamp and contents in one transaction. The pack_drops table can link multiple drops to a future award.

Only the local command supplies drops. The experimental fixture rule always grants one pack with one Dragon Zuk (base-209). Real eligibility, pack composition, login, character verification, event rosters and admin reversals remain open. Keep this server on loopback and out of public deployments. No live player data belongs in it.

## Planned drop ingestion

No server, credentials or network calls are needed to run the prototypes. Keep this boundary open until the January Drop Log review.

- Compare [Drop Log](https://mod.io/g/runescape/m/drop-log) with the official [Player Events API](https://developer.runescape.com/platform/modules/adventurers-log/player-events.html). Check actual supported exports before building an importer. Do not rely on direct access to private client storage.
- Test the 20-activity window, log settings, caching, group loot, chest finds and shared dungeon rewards. Compare manual refresh and staggered event checks. A four-hour gap can miss activity even when the API works correctly.
- Proposed intake fields include character ID, original source, source record ID when available, event time in UTC, received time, item, quantity, encounter and evidence status. Preserve legitimate identical drops. Reconcile overlapping records without double credit.
- Require character verification before awarding competitive progress. Treat player-uploaded JSON, CSV and screenshots as unverified. Minimise retained personal data.
- Allocate fragments, card IDs and trades on the server. Keep source records separate from public display exports. Design retry-safe writes and a review path for disputed drops.

## Team event responsibilities after the MVP

See [team events](../docs/team-events.md). Keep the source adapter independent of the reward rules. Persist the lineage from a qualifying personal drop through pack and card copy to team hand and score. Use unique award and round keys to make retries safe. Check roster membership, timing, ownership, trading reservations and played status on the server. Derive the team binder from individual copies. Use the same scoring function for preview and settlement, with rules fixed before signup.
