-- Reforge receipts are already opened. No new RuneScape drop is invented.
CREATE TABLE reforges (
    output TEXT PRIMARY KEY NOT NULL REFERENCES card_copies,
    recipe TEXT NOT NULL CHECK(recipe IN ('targeted','random'))
);
CREATE TABLE forge_inputs (
    output TEXT NOT NULL REFERENCES reforges,
    ingredient TEXT NOT NULL REFERENCES card_copies,
    PRIMARY KEY(output,ingredient)
);
CREATE INDEX forge_by_input ON forge_inputs(ingredient,output);

-- A reversed receipt releases its surviving ingredients. Preserve all history.
CREATE VIEW consumed_cards AS
    SELECT i.ingredient, i.output FROM forge_inputs i
    JOIN card_copies c ON c.copy_id=i.output
    WHERE NOT EXISTS (SELECT 1 FROM award_reversals r WHERE r.packId=c.packId);
CREATE TRIGGER natural_input BEFORE INSERT ON forge_inputs
WHEN EXISTS(SELECT 1 FROM reforges WHERE output=NEW.ingredient)
  OR EXISTS(SELECT 1 FROM consumed_cards WHERE ingredient=NEW.ingredient)
BEGIN
    SELECT RAISE(ABORT,'Already upgraded or consumed');
END;
DROP VIEW held_cards;
CREATE VIEW copy_history AS
    SELECT c.*,c.rowid AS sequence,c.current_owner_id AS holder FROM card_copies c;
CREATE VIEW held_cards AS
    SELECT c.* FROM copy_history c
    WHERE NOT EXISTS (SELECT 1 FROM consumed_cards s WHERE s.ingredient=c.copy_id);
CREATE TRIGGER no_spent_swap BEFORE INSERT ON trade_swaps
WHEN EXISTS(SELECT 1 FROM consumed_cards WHERE ingredient IN (NEW.x,NEW.y))
BEGIN
    SELECT RAISE(ABORT,'Cannot swap a consumed card');
END;

-- There can only be one generation of descendants.
CREATE TRIGGER invalidate_forge AFTER INSERT ON award_reversals
BEGIN
    INSERT OR IGNORE INTO award_reversals(packId,actor,teamId,reversedAt,reason)
    SELECT product.packId, NEW.actor, player.teamId, NEW.reversedAt, NEW.reason
    FROM card_copies source JOIN forge_inputs i ON i.ingredient=source.copy_id
    JOIN card_copies product ON product.copy_id=i.output
    JOIN players player ON player.id=product.owner_id
    WHERE source.packId=NEW.packId;
END;
