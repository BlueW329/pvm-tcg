ALTER TABLE packs ADD COLUMN earnedAt TEXT;

-- Version 1 awarded one pack per drop. Abort the migration if evidence is
-- missing rather than assigning a potentially incorrect spotlight time.
CREATE TRIGGER require_pack_earned_at BEFORE UPDATE OF earnedAt ON packs
WHEN NEW.earnedAt IS NULL OR (OLD.earnedAt IS NOT NULL AND NEW.earnedAt IS NOT OLD.earnedAt)
BEGIN
    SELECT RAISE(ABORT, 'Pack earn time is required and immutable');
END;

UPDATE packs SET earnedAt = (
    SELECT MAX(d.occurredAt)
    FROM pack_drops pd JOIN drops d ON d.id = pd.dropId
    WHERE pd.packId = packs.id
);

CREATE TRIGGER insert_pack_earned_at BEFORE INSERT ON packs
WHEN NEW.earnedAt IS NULL
BEGIN
    SELECT RAISE(ABORT, 'Pack earn time is required');
END;

DROP INDEX player_packs;
CREATE INDEX player_packs ON packs(playerId, openedAt, earnedAt);
