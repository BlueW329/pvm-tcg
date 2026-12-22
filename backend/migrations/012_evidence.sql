-- An event grant follows the participant across team moves. Admin access
-- comes from competition_admins and does not require joining a team.
CREATE TABLE drop_verifiers (
    eventId TEXT NOT NULL, playerId TEXT NOT NULL,
    PRIMARY KEY(eventId,playerId),
    FOREIGN KEY(eventId,playerId) REFERENCES registrations
);
CREATE TABLE drop_claims (
    id TEXT PRIMARY KEY NOT NULL,
    eventId TEXT NOT NULL, playerId TEXT NOT NULL,
    characterId TEXT NOT NULL REFERENCES characters,
    encounterId TEXT NOT NULL REFERENCES encounters,
    item TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
    occurredAt TEXT NOT NULL, submittedAt TEXT NOT NULL, notes TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','requested','escalated','rejected','approved')),
    -- Increment on every decision and evidence update. Reviewers must submit
    -- the revision they saw to prevent a delayed click approving a newer claim.
    revision INTEGER NOT NULL DEFAULT 1,
    -- Keep a stable player ID for revocation and the name at approval for cards.
    reviewer TEXT REFERENCES players, reviewerName TEXT, reviewedAt TEXT,
    -- Reversals live in award_reversals. Retain the approved claim and pack
    -- link so the original decision remains traceable after a correction.
    packId TEXT UNIQUE REFERENCES packs,
    FOREIGN KEY(eventId,playerId) REFERENCES registrations,
    CHECK((status='approved')=(packId IS NOT NULL)),
    CHECK(packId IS NULL OR (reviewer IS NOT NULL AND reviewerName IS NOT NULL AND reviewedAt IS NOT NULL))
);
CREATE INDEX claim_queue ON drop_claims(eventId,status,submittedAt);
CREATE INDEX claim_verification ON drop_claims(eventId,reviewer);
-- removed blocks reads before disk cleanup. purged records completion of
-- both file deletions. Retain the digest for future duplicate warnings.
CREATE TABLE drop_evidence (
    id TEXT PRIMARY KEY NOT NULL,
    claimId TEXT NOT NULL REFERENCES drop_claims,
    digest TEXT NOT NULL, bytes INTEGER NOT NULL,
    format TEXT NOT NULL, removed TEXT, purged INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX evidence_hash ON drop_evidence(digest);
CREATE INDEX evidence_claim ON drop_evidence(claimId);
-- Role and batch changes belong to the event even when no single claim applies.
CREATE TABLE drop_actions (
    id INTEGER PRIMARY KEY,
    eventId TEXT NOT NULL REFERENCES events,
    actor TEXT NOT NULL REFERENCES players, actorName TEXT NOT NULL,
    action TEXT NOT NULL, created TEXT NOT NULL, reason TEXT NOT NULL,
    claimId TEXT REFERENCES drop_claims, target TEXT REFERENCES players,
    details TEXT NOT NULL CHECK(json_valid(details))
);
CREATE INDEX drop_history ON drop_actions(eventId,claimId,id);
