-- Ordinary members have no role row. Changing teams invalidates a grant.
CREATE TABLE team_moderators (
    playerId TEXT PRIMARY KEY NOT NULL REFERENCES players(id),
    teamId TEXT NOT NULL REFERENCES teams(id)
);
-- One permanent correction per award. Keep the pack, source links and copies intact.
CREATE TABLE award_reversals (
    packId TEXT PRIMARY KEY NOT NULL REFERENCES packs(id),
    actor TEXT NOT NULL REFERENCES players(id),
    teamId TEXT NOT NULL REFERENCES teams(id),
    reversedAt TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) BETWEEN 1 AND 500)
);
CREATE VIEW active_packs AS
    SELECT p.*, p.rowid AS sequence FROM packs p
    WHERE NOT EXISTS (SELECT 1 FROM award_reversals r WHERE r.packId=p.id);
