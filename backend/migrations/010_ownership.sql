-- Snapshot v9's effective ownership once, before replacing the replay view.
CREATE TEMP TABLE prior_holders AS SELECT copy_id,holder FROM held_cards;
CREATE UNIQUE INDEX prior_holder_id ON prior_holders(copy_id);
DROP VIEW held_cards;
ALTER TABLE card_copies ADD COLUMN current_owner_id TEXT REFERENCES players(id);
UPDATE card_copies SET current_owner_id=(SELECT holder FROM prior_holders WHERE copy_id=card_copies.copy_id);
DROP TABLE prior_holders;
CREATE INDEX current_inventory ON card_copies(current_owner_id,design_id);
CREATE INDEX swaps_x ON trade_swaps(x,id DESC);
CREATE INDEX swaps_y ON trade_swaps(y,id DESC);
CREATE VIEW held_cards AS
    SELECT c.*,c.rowid AS sequence,c.current_owner_id AS holder FROM card_copies c;
CREATE TRIGGER require_initial_holder BEFORE INSERT ON card_copies
WHEN NEW.current_owner_id IS NOT NEW.owner_id BEGIN
    SELECT RAISE(ABORT,'Initial owner must be original collector');
END;
CREATE TRIGGER preserve_origin BEFORE UPDATE ON card_copies
WHEN NEW.copy_id IS NOT OLD.copy_id OR NEW.owner_id IS NOT OLD.owner_id
     OR NEW.packId IS NOT OLD.packId OR NEW.current_owner_id IS NULL BEGIN
    SELECT RAISE(ABORT,'Invalid ownership change');
END;
CREATE TRIGGER settle_swap AFTER INSERT ON trade_swaps BEGIN
    UPDATE card_copies SET current_owner_id=NEW.b WHERE copy_id=NEW.x AND current_owner_id=NEW.a;
    SELECT CASE WHEN changes()<>1 THEN RAISE(ABORT,'Stale first holder') END;
    UPDATE card_copies SET current_owner_id=NEW.a WHERE copy_id=NEW.y AND current_owner_id=NEW.b;
    SELECT CASE WHEN changes()<>1 THEN RAISE(ABORT,'Stale second holder') END;
END;

ALTER TABLE discord_flows ADD COLUMN remember INTEGER NOT NULL DEFAULT 0;
ALTER TABLE discord_handoffs ADD COLUMN remember INTEGER NOT NULL DEFAULT 0;
CREATE TABLE team_moves (
    id INTEGER PRIMARY KEY,
    starts TEXT NOT NULL, ends TEXT NOT NULL,
    playerId TEXT NOT NULL REFERENCES players,
    actor TEXT NOT NULL REFERENCES players,
    fromTeam TEXT NOT NULL REFERENCES teams,
    toTeam TEXT NOT NULL REFERENCES teams,
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
    created TEXT NOT NULL, CHECK(fromTeam<>toTeam)
);
CREATE INDEX moves_by_player ON team_moves(playerId,id DESC);
