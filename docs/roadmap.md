# MVP delivery plan

For the two-pack clan league, follow the [league build order and decisions](league-roadmap.md). This page describes the original shared-copy collection MVP.

See the [current pilot checklist](pilot-readiness.md) for verified features and deployment gaps.

**Release test:** A linked player earns a qualifying RuneScape drop, receives a pack, opens it once and sees the resulting copies in their personal and team binders. After a reload, a server restart and a repeated sync, the same copies remain. An admin can explain and correct a mistake.

## Reuse the existing work

Keep the standalone [studio](../studio/), [renderer](../renderer/), [binder](../website/) and [catalogue](../data/base-set.json). The studio is an authoring tool. Players load a shared design and a small ownership record. Never store an entire image for each player copy. Start with one illustrated design and placeholders for the rest. Preserve existing project files and pvm-web-1 exports.

## Build in this order

| Order | Work | Exit test |
| --- | --- | --- |
| 1 · Fixture | Agree on the shape of one drop, pack, design and owned copy. Start with the [synthetic example](../tests/fixtures/collection.json). | One earned copy has one owner and appears in both binders. No personal data is needed in the shared design. |
| 2 · [Local API](../backend/) | Build the smallest persistent backend. Add a migration, two seeded players, one team, test-only drop input, award and open operations, and binder reads. | Run the acceptance checks below against a real test database. Restart the service and repeat. |
| 3 · [Participant site](../participant/) | Connect the existing binder to the backend. Add a pending pack list, open action, player/team switch and collection counts. | Two test players see the right cards and standings after a reload. One shared asset can display two different collectors. |
| 4 · [Moderation](../backend/README.md#team-award-review) | Test operator-granted team roles, award lookup and reversal on the local server. | An unrelated player cannot open another player's pack. A moderator can investigate and reverse a bad award with a reason and audit trail. |
| 5 · [Fixture tracker](../backend/README.md#fixture-drop-tracker) | Exercise manual refresh, scheduled sync, overlapping history, retry and gap reporting locally. After the January review, connect the first viable live source. | Replay a real, consented session against known drops. Show which were accepted, missed or ambiguous. Retrying never doubles rewards. |
| 6 · [Recovery rehearsal](../backend/README.md#backup-and-recovery) | Repeat the synthetic two-team restore test before a private pilot. Run [tracker health checks](../backend/README.md#pilot-monitoring) and the [throttled Chrome rehearsal](../backend/README.md#binder-performance-rehearsal). Confirm performance on physical devices and operator recovery before wider invitations. | Restore into a clean database. Verify the same inventories. Test 18 different cards on a slower laptop, including low power and mobile. |

The order describes dependencies. Investigate actual source coverage and character verification in parallel as soon as possible. Defer the live adapter choice until the January Drop Log review. If the source cannot distinguish a drop reliably, send it to review. Never invent missing details.

## First backend change

Use the fixture as an input and expected result, not a production drop table. Keep the synthetic adapter inaccessible outside local development and tests. The one-drop, one-pack, one-card rule exists only for this check.

1. Ingest the same source record twice. Store one accepted drop and issue one pending pack to player A. A new qualifying record with a different source identity must still count, even for the same item and timestamp.
2. Open that pack twice, including two concurrent attempts. Commit the contents and opened state together. Both requests return the same copy ID. Never reroll after a timeout.
3. Player A owns one copy. Player B owns none. Their team sees the same copy exactly once. A second copy of the same design increases inventory but leaves the distinct-design count unchanged.
4. Restart and re-read. Trace the copy back to its pack, player and drop. Reject forged ownership from an imported display file.
5. Keep duplicate prevention in the database with unique award keys and transactional writes. Let awards refer to multiple source drops later, so fragment rules can change without rewriting ingestion.

## Boundaries that prevent rework

- **Tracker → backend.** Translate source records into a common format. Keep source identity, original UTC time, received time and evidence quality. The tracker cannot choose cards or issue awards.
- **Backend → binder.** Return design IDs, copy IDs and permitted provenance fields. Derive team inventory from eligible member copies. Use unique standard designs for provisional progress and show Jokers separately. Define roster changes before allowing mid-event transfers.
- **Studio → asset library.** Export design creates a neutral asset. The binder stamps variable fields from the selected copy. Keep the old scan format viewable. Never treat editable JSON as evidence of ownership.
- **Admin → backend.** Reuse the same award and reversal logic. Record actor, reason, time and affected records. Start with lookup, sync status, retry and correction. Add a settings dashboard only when a real need appears.

## How to work each change

Pick the first unfinished exit test. Make one small branch, add a failing case, implement the smallest change that passes, run the suite, then demonstrate the result before merging. Record decisions that affect an interface or saved data. Keep test fixtures separate from real accounts.

Parallel work can include gathering a few approved screenshots, testing the binder and clarifying Jagex permissions. Defer bulk artwork, final drop rates, event scheduling, trading, daily poker, prizes and a permanent hosting commitment. The [event design](team-events.md) remains available for a later release.
