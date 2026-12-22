# Manual drop verification

This works with web events in the collection server and the private pilot. It does not poll RuneScape. A human decides whether the evidence is sufficient. The test pack dispenser is a separate feature and is still present in pilot mode.

## Submit a drop

1. Link and verify your character, register and select the event. Use **Drops → Submit drop**. Enter the boss, drop name, stack size and UTC drop time. You can submit during the event and for 12 hours after it ends. The drop itself must have occurred during the event, before submission.
2. Paste with Ctrl+V, drag images onto the upload area or choose from your gallery. Check the preview and remove unwanted images. Crop private chats before sending. Reviewers can download the exact original including metadata. You can attach one to three still images per upload, up to 50 MiB and 100 megapixels each. PNG, JPEG, WebP and HEIC are supported with the deployment dependencies. Some browsers cannot preview HEIC locally.
3. Check **My submissions**. If the verifier requests more evidence, open the same submission and attach more screenshots. This remains available after the grace period. A timeout does not mean the upload failed. Check the list before starting over.
4. Approval grants the original claimant one standard pack per drop, regardless of stack size. Refresh Packs after approval. The award is earned at the reported UTC time, even if verified tomorrow. Open the card to see the verifier and submission ID.

## Verify

The organiser uses **Events → Manage → Drop verifiers & evidence** to grant or remove a registered player's event-specific access with a reason. The organiser can always review. Use **Drops → Review queue** to switch from your own submissions to reviewing. This retains your signed-in identity. Self-approval is allowed and audited. Reviewers can read all teams' evidence for this event.

Open a submission, check the player, item, time and screenshot. Tap to zoom or download the original. Approve, reject, request evidence or escalate to the organiser. All actions except approval need a note. Review notes are visible to the claimant. Server-side checks use current permissions and the exact submission revision. A second decision on an old revision is refused, even after an upload or role change.

The repeated-file warning compares SHA-256 of original bytes within the event, including previous submissions whose images were deleted. A matching screenshot may legitimately show two drops. Review the matching entries before acknowledging the warning. Cropping or recompressing an image changes its digest. This check cannot prove the drop is unique or genuine.

## Corrections

- A single incorrect award can be reversed under **Review event awards**.
- Removing a verifier grant leaves past decisions intact. A competition ban immediately blocks reviewing and reverses the banned player's own awards using the existing competition rules.
- For suspect approvals, select the past or banned verifier under **Drop verifiers & evidence**. Preview the event-specific impact, enter the reason and exact confirmation phrase, then confirm. This removes the verifier grant and reverses all still-active packs that person approved in this event, including opened copies. Other verifiers' approvals are preserved. Admin permissions are unaffected. The existing trade repair logic follows revoked copy IDs and issues compensation credits. A stale impact preview must be repeated.
- The drop activity log records submissions, decisions, grant changes, bulk revocations and evidence cleanup. Standard award reversals and competition bans also appear in their existing ledgers.

## Storage and cleanup

Originals and review previews live beside the SQLite file in a private directory ending in .sqlite.evidence. No expiry job deletes them. After the event ends, select a batch of the oldest 10, 25, 100, 500 or all eligible submissions. Only approved and rejected submissions are eligible. Review the count and size, give a reason, type the confirmation phrase and accept the final warning. Wait for disputes to close before deleting evidence. Open requests and escalations are protected.

Deletion removes original and preview files. It preserves hashes, decisions, card provenance and awards. Failed file removals stay inaccessible and can be retried from the same screen. Backups and separately downloaded copies are outside this action.

## Operator checklist

- Back up the current database before migrating. Install the updated backend requirements and proxy configuration. Apply schema 012 by starting the new service. Use the same revision when verifying or restoring a database.
- Allow multipart uploads only on the exact upload route at the larger limit in the example Caddyfile. Keep the smaller limit elsewhere. The app expects a Content-Length header. Check upstream proxy settings with an actual phone and large screenshot.
- Monitor private data and temporary disk usage. Multipart files spool to temporary storage. The server limits concurrent upload requests per process and serializes image decoding. Allow memory for large images and keep the deployment single-process.
- The database snapshot includes evidence metadata, not image bytes. Back up the private evidence directory separately with matching access restrictions. Rehearse restoring a database and its evidence together. Retire backup copies according to your own retention policy.
