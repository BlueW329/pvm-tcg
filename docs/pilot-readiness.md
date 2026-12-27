# Collection pilot readiness

[Private deployment guide](../deploy/README.md) · [Local test commands](../backend/README.md)

The pilot tests whether a clan can register, organise teams, collect packs and correct mistakes. Use its own empty database. The live drop-to-pack MVP still needs a real data provider.

| Area | Verified in the repository | Remaining work |
| --- | --- | --- |
| Access | Discord-only flow with simulated provider, invite checks, remembered sessions, manual RSN linking and account reassignment | Try real Discord on the final host. Rehearse lost-login recovery and moderator access with volunteers. |
| Competition | Event-specific signups, question prompts, separate JSON responses, manual team changes and conflict checks | Decide final questions, automate team balancing if needed, define final standings cutoff for unopened packs. |
| Website | Two browser sessions exercise registration, assignment, ten-pack claim, opening, both binders and reversal. Layout checks span 320 to 1280 pixels. | Check actual touch devices, older laptops and real networks. Replace shared placeholder art with final neutral designs. |
| Rewards | Server-controlled pilot batch across six materials, deterministic draws, stable design and copy IDs, separate earn and open times | Choose qualifying item IDs and rules. Spotlight weighting and fragments are future work. |
| [Manual evidence](drop-review.md) | Private screenshot uploads, event verifiers, self-review, duplicate warnings, concurrent award checks, reviewer revocation and cleanup | Test large mobile uploads through the deployed proxy and restore evidence alongside the database. |
| Tracking | Synthetic ingestion, replay, roster filtering and duplicate handling | Evaluate Drop Log coverage, authorisation, stable drop identity, timestamps and gap recovery before implementing live sync. Rehearse an actual drop through restart and replay. |
| Moderation | Event-scoped corrections, disqualification, copy audit, stored owner, clean onward payments preserved, compensation ledger and rollback tests | Establish appeal and reinstatement procedure before prize events. |
| Trading and play | Internal swap and ownership tests include thousands of transfers | Participant exchange, token spending and refunds, daily poker, card consumption, scoring and prize settlement remain outside the pilot. |
| Operations | SQLite snapshot and restore tests, service and timer templates | Configure DNS, HTTPS, Discord, monitoring and off-host backups. Run a restore drill on the host. |

The pilot has no live tracker, practice preview or unlimited pack endpoint. Standings measure collection progress. A late opening can still change results. Keep prize competitions closed until event settlement, data integrity and the [known pre-live bug checklist](league-design.md#known-bugs-to-fix-before-build--live-todo) have been resolved and rehearsed.
