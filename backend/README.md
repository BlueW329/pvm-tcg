# Local collection server

Run from the repository root with Python 3.12. This is a local development service for the [synthetic example](../tests/fixtures/collection.json). It does not contact RuneScape. The studio and binder demos still work independently.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements-test.txt
python -m unittest discover -s backend -p 'test_*.py'
python -m backend.local drop demo-01
python -m backend.local serve --demo-tokens
```

On Windows use `py -3.12 -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell. Use [requirements.txt](requirements.txt) for runtime only.

The service listens on 127.0.0.1 port 8001. Only the optional --demo-tokens flag prints temporary bearer tokens for player-a and player-b. Both belong to test-team. Use a second terminal and substitute player-a's token and the returned pack ID.

```sh
API=http://127.0.0.1:8001/api/v1
AUTH="Authorization: Bearer REPLACE_TOKEN"
curl -H "$AUTH" "$API/packs"
curl -X POST -H "$AUTH" "$API/packs/REPLACE_PACK_ID/open"
curl -H "$AUTH" "$API/binder"
curl -H "$AUTH" "$API/team/binder"
```

Repeat the open request to retrieve the same result. Try player-b's token to see the shared copy in the team view and an empty personal binder. With the virtual environment active, issue another drop with `python -m backend.local drop demo-02 --character character-b`. Reusing demo-01 for a different character fails because the fixture uses globally unique source IDs.

## Participant accounts (local API)

Use `python -m backend.local serve` to test without fixture tokens. Use synthetic names and fresh test passwords. Never enter Jagex credentials or Jagex security codes. Migration 003 adds accounts, sessions and character verification. Use a separate database for testing.

1. POST `/api/v1/register` with JSON fields `username` (3–32 letters A–Z, digits, hyphens or underscores, case insensitive) and `password` (15–256 characters). Registration returns a bearer token. POST `/api/v1/login` with the same fields for a new session. Keep tokens in memory. Sessions expire after 24 hours. POST `/api/v1/logout` to revoke the current token.
2. With the bearer token, POST `/api/v1/character` with `{"name":"Test Hero"}`. The response contains a code valid for 15 minutes. A new request replaces the old code. GET `/api/v1/me` shows the username, playerId and verified character. Until approval, both playerId and character are null and collection routes return 403.
3. For the planned clan pilot, the applicant sends their own site username and PvM TCG code privately in-game to the designated admin. Never relay another person's code. The admin reads the actual sender name in the game client. For local testing simulate that exchange. The operator runs `python -m backend.local verify Collector "Test Hero" --team test-team` and enters the code at the prompt. No public approval endpoint exists.
4. Simulate a qualifying drop with `python -m backend.local drop demo-03 --rsn "Test Hero"`. Check the pending pack with the participant token. The verified name maps to a stable internal character ID. A pending claim never reserves the name.

The local MVP allows one verified name per account. The operator assigns the existing team at verification. Name changes, name reuse and recovery require further work before live tracking. Public activity alone does not establish ownership. See [RuneScape Adventurer’s Log](https://developer.runescape.com/platform/modules/adventurers-log/index.html).

Passwords use salted [scrypt](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) with N=32768, r=8 and p=3. Sessions and verification codes are stored as digests. Login and registration share a limit of 10 attempts per minute per client IP. Keep the prototype local. Public deployment still needs HTTPS, browser session handling, recovery and proxy-aware rate limits.

## Website and hiscores

Open [the website](http://127.0.0.1:8001/) with the local server running. Sign in again after a reload because browser tokens stay in memory. Use the refresh button to fetch new awards. For additional teams, run `python -m backend.local create-team "Dawn Guard"` before verifying members.

Without an event, hiscores show all-time collection progress. To scope the board to a single UTC window, start the server with the following options.

```sh
python -m backend.local serve --event "Winter Clan League" --start 2026-12-18T00:00:00Z --end 2026-12-25T00:00:00Z
```

All verified characters participate. Team membership is assumed fixed. Unique standard designs from opened packs earned in [start, end) determine rank. An opening after the end still updates this provisional board. Shared designs count once per team. Ties share rank and Jokers are informational. This local view does not implement signups, roster snapshots, final settlement or poker scoring.

## API contract

| Method and route under /api/v1 | Result |
| --- | --- |
| GET /hiscores | Event window or null, ranked players and teams |
| GET /packs | Pending packs for the authenticated player, earliest earned first |
| POST /packs/{id}/open | Empty request body. Returns `{pack, copies}` on first open and on retries |
| GET /binder | Personal `{copies, standardDesigns, jokerDesigns}` |
| GET /team/binder | Same shape for current team members combined |

A pack has id, playerId, sourceIds, state, earnedAt and openedAt (UTC or null). A copy has id, packId, designId, ownerId, kind, earnedAt and openedAt. Count inventory with copies.length. Progress counts distinct design IDs by kind. The server derives ownership from the pack recipient and stores no artwork. Missing credentials return 401, missing or unowned packs return 404, and a nonempty open body returns 422.

## Pack timing and future boss spotlights

The backend sets `earnedAt` once from the qualifying drop's `occurredAt` in UTC. The tracker receipt time (`receivedAt`) measures sync delay. Opening sets only `openedAt`. Both binder views read the original earn time from the pack. Clients cannot supply it when opening.

For a future boss spotlight, check the linked encounter and use `start <= earnedAt < end`. A 19:59 drop during a 19:00–20:00 UTC window qualifies even if received at 23:00 and opened tomorrow. A pack earned at 18:59 stays ordinary when opened at 19:30. A drop exactly at 20:00 falls outside the window.

## Reproducible draws

Migration 004 creates a private 32-byte seed for each existing player and assigns one to each new player on creation. Seeds stay in SQLite. Keep a protected backup of the full database after enrollment and before the event. A fresh registration creates a different seed.

New synthetic awards use `standard-v1`. Opening derives a draw from the player's seed and a JSON array containing the rule, source, source record ID, card slot and rejection counter. The HMAC-SHA256 result selects one of 5,200 equally likely tickets. The 52 positions have equal probability within each material. The weights are fixed at 50/27/15/6/2 for Bronze through Dragon. Joker and spotlight rules remain deferred.

When recovering, restore the player seeds and original source identities with the original rule version. Preserve existing copies when available. Replaying a lost award can recreate its design even when insertion order and generated UUIDs change. Only restoring the original records recovers the exact copy UUID and opening timestamp. Keep historical draw functions unchanged. Future changes require a new version and future spotlight rules must preserve the window active at earn time.

The isolated preview uses a browser-local practice seed. Reset preview clears openings while retaining this seed. Clearing site storage discards it. Existing demo rewards revealed before the migration retain their original designs.

## Persistence and limits

SQLite defaults to `~/.pvm-tcg/local.sqlite` outside the checkout. For a fresh sandbox pass the same `--db PATH` before each subcommand. Startup applies pending migrations and seeds the team. Migration 002 backfills pending and opened packs from their linked drops. A pack without source evidence aborts the upgrade and leaves the original database intact. Startup preserves existing data. The database enforces source and award uniqueness. Pack opening commits its timestamp and contents in one transaction. The pack_drops table can link multiple drops to a future award.

The operator can provide synthetic drops through the CLI or fixture tracker. Previously issued fixture-zuk-v1 packs still grant Dragon Zuk (base-209). Real eligibility, pack composition, automated verification and locked event rosters remain open. Keep this server on loopback and out of public deployments. No live player data belongs in it.

## Planned drop ingestion

No server, credentials or network calls are needed to run the prototypes. Keep this boundary open until the January Drop Log review.

- Compare [Drop Log](https://mod.io/g/runescape/m/drop-log) with the official [Player Events API](https://developer.runescape.com/platform/modules/adventurers-log/player-events.html). Check actual supported exports before building an importer. Do not rely on direct access to private client storage.
- Test the 20-activity window, log settings, caching, group loot, chest finds and shared dungeon rewards. Compare manual refresh and staggered event checks. A four-hour gap can miss activity even when the API works correctly.
- Proposed intake fields include character ID, original source, source record ID when available, event time in UTC, received time, item, quantity, encounter and evidence status. Preserve legitimate identical drops. Reconcile overlapping records without double credit.
- Require character verification before awarding competitive progress. Treat player-uploaded JSON, CSV and screenshots as unverified. Minimise retained personal data.
- Allocate fragments, card IDs and trades on the server. Keep source records separate from public display exports. Design retry-safe writes and a review path for disputed drops.

## Team event responsibilities after the MVP

See [team events](../docs/team-events.md). Keep the source adapter independent of the reward rules. Persist the lineage from a qualifying personal drop through pack and card copy to team hand and score. Use unique award and round keys to make retries safe. Check roster membership, timing, ownership, trading reservations and played status on the server. Derive the team binder from individual copies. Use the same scoring function for preview and settlement, with rules fixed before signup.

## Catalogue operations

Migration 005 retains the original design, copy and pack identifiers. The catalogue holds 280 permanent design keys and 52 encounter keys. Use [Studio](http://127.0.0.1:8001/studio/) to export a neutral design, then run these examples from the project root using an isolated local database. Item 1234 is a synthetic example.

```sh
python -m backend.local install-design /path/to/base-209.design.json
python -m backend.local map-item 1234 1 Dragon
python -m backend.local drop test-001 --item 1234 --character character-a --event "Winter League"
python -m backend.local map-item 1234 15 Prismatic
python -m backend.local drop test-002 --item 1234 --character character-b
```

The operator chooses the material tier and either the deck slot (1–52, or 1–20 for Prismatic) or global number. Common and Uncommon each cover two tiers, so use the precise material. Changing a mapping affects only future awards. Item-linked test packs retain a fixed design. Ordinary drops without --item use the existing seeded standard rule. Back up mappings and issued awards together for historical recovery.

Shared artwork is stored once per design. Installing an asset replaces that template for all copies and grants no ownership. The participant site requests only thumbnails for visible owned designs, with the full face and back available on inspection. An event supplied on the synthetic drop is recorded on the pack. Missing events render as a dash. The copy timestamp is the opening time, distinct from earnedAt for spotlights. Shared encounter rewards show the item ID when the precise source is unavailable.

## Team award review

Migration 006 gives existing players the member role by default. With a verified synthetic character, the local operator can grant or remove team review access.

```sh
python -m backend.local set-role "Test Hero" moderator
python -m backend.local set-role "Test Hero" member
```

Run only the intended command. Refresh the participant site, open the account menu and choose **Review team awards**. Search by verified character name or exact source, pack or copy ID. An empty query shows the latest 50 awards. Expand a result to inspect the drop, receipt time, rule, event and copies. Enter a reason and confirm to reverse the entire award. This is permanent in the MVP.

The API checks the signed-in moderator's current team on every lookup and reversal. GET `/api/v1/moderation/awards?q=...` returns up to 50 team records. POST `/api/v1/moderation/awards/{pack_id}/reverse` accepts only `{"reason":"Duplicate record"}`. It records the actor, team, timestamp, reason and pack in the same transaction. Repeating the operation returns 409. The original source identity, pack and copies remain available for audit. Replaying a reversed drop returns its original pack with state `reversed`. No new pack is issued. Refresh other open clients to see updated totals.

## Fixture drop tracker

Use an isolated test database and an already verified test character. Keep the fixture outside the checkout. The sample generator refuses to overwrite a file.

```sh
python -m backend.local fixture-example --rsn "Test Hero" "$HOME/pvm-fixture.json"
python -m backend.local serve --fixture-feed "$HOME/pvm-fixture.json"
```

Sign in as the linked account. Open the account menu and choose **Sync drops**. The server checks at startup, so the two test packs may already be visible. A second check adds zero packs. Open one and repeat the check. The original card stays in both binders. Without the flag, the tracker routes and controls are absent.

### Feed contract

The file is a JSON object keyed by internal character ID. Each value has a `through` integer and a `records` array. Each row is a synthetic drop from [the example](../tests/fixtures/collection.json) plus a positive integer `seq`. Sequences start at 1 per character. The same source ID must always identify the same drop globally. This sequence guarantee belongs to the test feed only. A future adapter must demonstrate how it detects missing history.

- `through` is the highest sequence the source claims exists. The app remembers the highest value seen. Overlapping and out-of-order windows are allowed. An older window cannot erase a gap. Publish a complete replacement file atomically.
- For a gap test, change `through` from 2 to 3 while leaving the two generated records intact. Sync, then append a third row with `seq` 3 and a fresh source ID. The next sync clears the gap and adds one pack. Never renumber an old row.
- A check runs every four hours for each configured character. The scheduler checks due times once a minute and retries gaps or errors after five minutes. Manual sync runs immediately. SQLite retains due times and receipts across restarts. Stop the service before changing databases.
- Conflicts, invalid identities and unknown items need operator review. Correct the fixture or item mapping and retry. A missing count includes unaccepted sequence numbers. Issues can also refer to an already accepted sequence. The status shows up to ten issue messages. Replaying a reversed award never replaces it.
- Limits are 2 MB per file and 1,000 records per character per snapshot. This is a local simulation. There is no network adapter, player file submission or proof of RuneScape drop coverage.

GET `/api/v1/tracker` reads the last check. POST `/api/v1/tracker/sync` accepts an empty body only. Both resolve the character from the authenticated player. Times in reports are Unix seconds. Earned times remain the original UTC drop times. Only drops inside the configured event window receive its label.

## Test pack dispenser

Run `python -m backend.local serve --test-packs` to enable the dispenser for all linked accounts on this server. Sign in, open **Packs** and select **Spawn 10 test packs**. This feature requires the account-backed site at the server root. The static sample binder remains independent.

Each click creates ten persistent sealed packs for the authenticated player. Expect two Bronze, two Steel, two Mithril, two Rune, one Dragon and one Prismatic. A batch draws ten distinct designs from the catalogue. Different batches can repeat cards. These forced tiers test coverage and do not change normal drop odds.

Opening uses the usual pack route. Cards enter the personal and team binders, count in applicable standings, and retain separate UTC earn and opening times. Test records have evidence `test-pack`, rule `test-pack-v1` and a humorous source visible in the card details and moderator review. The item label is the tier. Normal moderator reversals apply.

Restart without the flag to disable issuance. Existing packs remain openable and their copies remain in the database. Only enable this option where test awards are intended to count. Repeating an empty POST to `/api/v1/test-packs/{batch_uuid}` for the same player and batch returns the same pack IDs.

## Backup and recovery

Use a private directory outside the checkout. The operator runs these commands on the server. No web account has a backup or restore endpoint. The examples use the default live database and new destination names. For a custom live database, pass `--db PATH` before `backup` or `verify-db`.

```sh
python -m backend.local verify-db
python -m backend.local backup "$HOME/.pvm-tcg/backups/before-pilot.sqlite"
python -m backend.local --db "$HOME/.pvm-tcg/backups/before-pilot.sqlite" verify-db
python -m backend.local restore "$HOME/.pvm-tcg/backups/before-pilot.sqlite" "$HOME/.pvm-tcg/recovered.sqlite"
python -m backend.local --db "$HOME/.pvm-tcg/recovered.sqlite" verify-db
```

- Back up after enrolment, before an event or migration, and regularly during a pilot. SQLite takes a consistent snapshot while the server is running. Keep a separate protected copy off the server. Snapshots are unencrypted and contain account records, draw seeds and player history. Never upload them to GitHub or share them with participants.
- Each destination must be unused, including SQLite journal files. Use a private local filesystem with hard-link support. The tools check the current schema version, SQLite integrity, foreign keys, pack ownership, draw seeds and copy links before publishing. The aggregate report excludes reversed packs and cards from active counts.
- Compare the restored counts to the snapshot report. Verify a known collection and its team binder. Pending packs keep their draw inputs. Sessions and pending verification codes are cleared on the copy, so players must sign in again and request fresh codes if needed. The live server stays signed in.
- For cutover, stop the old server and run `python -m backend.local --db "$HOME/.pvm-tcg/recovered.sqlite" serve`. Supply the original event options and feed path separately. Keep the previous database until the recovery is confirmed. Changes made after the snapshot need separate reconciliation. Only restore trusted snapshots made with the matching schema.

Run `python -m unittest backend.test_recovery` to rehearse with four synthetic accounts on two teams, including a reversed award, overlapping tracker data and the next draw from each pending pack.

## Pilot monitoring

Run the read-only health command on the operator's machine. Point it at the same database and optional test feed used by the server.

```sh
python -m backend.local health
python -m backend.local --db "$HOME/.pvm-tcg/local.sqlite" health --fixture-feed "$HOME/pvm-fixture.json"
```

The command prints one JSON report with aggregate counts. It does not create or migrate a database, trigger a sync, open packs or send notifications. A scheduler can run it every few minutes and alert on nonzero exit codes.

| Exit | Meaning | Operator action |
| --- | --- | --- |
| 0 | `ok` or `idle` | Idle means no checks recorded. Pass the feed path if tracking should already be running. |
| 1 | `attention` | Inspect the feed, last sync reports and scheduler. |
| 2 | `error` | Check the database path and permissions, then use `verify-db` to investigate. |

- `tracked` counts stored character reports. `pendingPacks` excludes reversals. Neither count is a warning.
- `missing` counts gaps in accepted sequences. `issues` counts reported problems. They can overlap. Investigate with the affected player's sync report before correcting a fixture or item mapping.
- `overdue` counts checks more than one polling interval (60 seconds) late. Confirm the service is running with the correct feed and database.
- With a feed path, `unchecked` counts configured linked characters without a first report, `absent` counts previously tracked characters missing from the file and `feedUnavailable` flags a missing, unreadable, malformed or empty top-level feed. `unlinked` flags unknown or no-longer-eligible characters. Individual row validation happens during sync.

This checks stored sync progress. It does not probe HTTP availability or guarantee that a source contains every RuneScape drop.

## Binder performance rehearsal

The Chrome check in `tests/browser_check.py` installs 18 different neutral Studio exports in a temporary database and opens their packs. It records login-to-decoded-spread time on a desktop viewport and eight nine-card page turns at phone width with low power enabled. Chrome runs at 4× CPU slowdown. The check rejects full-face downloads before inspection, missing provenance stamps, and animated low-power turns. Timings include image decoding and two animation frames. Treat them as diagnostics because hosted runners vary.

Before inviting players, repeat the check on a slower physical laptop and a phone using representative clan artwork. Try cold load, repeated page turns, inspection and flipping. Confirm text is readable, card counts stay consistent and the binder settles when untouched.

## Discord sign-in

Before upgrading, take a private backup with the previous version. Migrations 008 through 010 run on normal startup. Install the updated runtime requirements. This integration is optional. With no Discord settings, the existing password login continues unchanged.

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create or select an application. Under OAuth2, register the exact redirect URI `http://127.0.0.1:8001/api/v1/discord/callback` for local tests. Use the same host when opening the site. No bot or server permissions are required.
2. Set `PVM_DISCORD_CLIENT_ID`, `PVM_DISCORD_CLIENT_SECRET` and `PVM_DISCORD_REDIRECT_URI` in the server process environment. Keep the secret out of the repo, chat, logs and frontend. There is no automatic .env loader. Restart the local server. Discord endpoints are absent unless all settings are configured. The server rejects incomplete configuration.
3. New participants choose **Continue with Discord**. Existing users should sign in with their password and use **Profile → Link Discord** first. A Discord ID can belong to one local account only. Display names never trigger a merge. If someone accidentally created a second account, do not move their character or remove database records manually. Resolve the ownership conflict before enrollment.
4. Verify the RuneScape character using the normal in-game code. The generated website username is shown with the instructions. New sessions reuse the same account, player, collection and draw seed. Any Discord user can initiate sign-in. Discord membership and clan eligibility are not verified by login.

The server uses the [Discord authorization code flow](https://docs.discord.com/developers/topics/oauth2) with the identify scope, S256 PKCE and browser-bound state. It stores the Discord ID, account association and timestamps. OAuth access and refresh tokens are not stored. A short-lived, single-use cookie hands the browser a local session. Without **Keep me signed in**, the website holds a session token in memory and reloading requires sign-in. Opting in on Discord sign-in sets a local HttpOnly, SameSite=Strict cookie for a fixed 14 days (Secure under HTTPS). The database stores a digest. Sign out to revoke the session on this device. Leave it unchecked on shared devices. Recovery snapshots omit pending flows, handoffs, sessions and verification claims. Disable request query logging on any future proxy to keep callback codes out of logs. This setup is still for loopback testing.

## Competition disqualification

Configure the event with the existing `--event`, `--start` and `--end` options. The UTC interval identifies a competition. Keep its start and end fixed and do not overlap events. This version supports one configured competition at a time. Changing the event name alone does not reset a ban.

Grant the verified organiser access with `python -m backend.local set-role "Test Hero" admin`. This grants cross-team competition access and the organiser's own team moderation rights. Switch to `moderator` or `member` to revoke admin rights. Ordinary team moderators cannot ban participants.

In **Profile → Competition admin**, select a participant, inspect the impact, supply a reason and confirm. Existing bans show the actor ID, timestamp and reason. This is a permanent competition action. There is no automatic reinstatement.

- The ban is tied to the verified player. The account, original collector, source and audit history remain. Opened and unopened packs earned from the start inclusive to the end exclusive are reversed. Late imports in the same interval are reversed automatically. Other dates remain intact. The banned player no longer ranks in the competition or has competition moderation access.
- The internal swap ledger records two physical copies per exchange. Only swaps containing a copy from a revoked pack are undone, even if the same copy changed hands repeatedly. A trader’s identity alone never invalidates a swap. A legitimate payment returns to its previous holder only if no later valid transfer supersedes it. Otherwise its latest valid holder keeps it and the earlier counterparty gets the bonus token without a duplicate card. Each eligible participant affected by an undone trade receives one bonus token for that trade. Reversing a single award uses the same mechanism. The profile shows credits for the current event. There is no player exchange or spending UI yet.
- Before enabling trading, settle token spending and refunds, abuse limits, locked hands, prize reconciliation and appeals. Already delivered in-game prizes require human review. Restoring a pre-ban backup also restores the older audit history. Reconcile all subsequent corrections before reopening the event.

### Reading the audit history

Open **Profile → Competition admin → View competition audit**. Only competition admins can read this cross-team view. It lists team moves, bans, reversed packs and swaps in the configured competition, ordered by the most recent change in UTC. An undone swap shows the original trade time and who received each bonus token. A pack reversal identifies the recorded actor, which may be the admin whose ban automatically rejected a late award.

Search by character, card title, reason or exact record ID. Expand a swap and choose **Trace this copy** to see just that physical card's swaps and any pack reversal. A valid payment can appear in both reversed and kept trades. The award label describes its current validity. Names and titles are current display values. Expand **Record IDs and exact time** for stable references. This is a read-only view over the existing ledgers. For ordinary awards, drops and supporting evidence, use **Review team awards** within your team.

### Managing teams and ownership

With an event configured, use **Profile → Competition admin → Manage teams**. Select a verified player, choose another team or create one with the move, enter a reason and confirm. Admins cannot move themselves or disqualified players. The roster shows current team sizes. Changes affect the single shared roster, including all currently held cards, future pack openings and standings. Refresh other open clients to see them. There are no separate historical roster snapshots yet.

The operator grants access by player ID through the verified character using the role command above. A team move removes a team moderator's grant. Competition admins retain their global role and moderation of their new team. Moves record the actor, player, source, destination, UTC timestamp and reason in the competition audit. They never rewrite trade records.

Migration 010 backfills current owners from the previous view. The immutable collector is card_copies.owner_id. The indexed current_owner_id is updated with the swap, and trade_swaps.x and y index the copy UIDs. Reversals repair only touched UIDs using surviving trades. Reversed awards remain excluded from inventory. Snapshot verification checks ownership against history.

SQLite serializes writers from the first eligibility check through commit or rollback with BEGIN IMMEDIATE. No lock is held during the confirmation dialog. A stale team or move version rejects the change. Reload the roster before trying again. A competing writer can wait up to ten seconds for the lock.
