CREATE TABLE encounters (
    encounter_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL
);
CREATE TABLE card_designs (
    design_id TEXT PRIMARY KEY NOT NULL,
    number INTEGER NOT NULL UNIQUE,
    slot INTEGER NOT NULL,
    material TEXT NOT NULL,
    frame TEXT NOT NULL,
    title TEXT NOT NULL,
    rank TEXT NOT NULL,
    suit TEXT NOT NULL,
    kind TEXT NOT NULL,
    art INTEGER NOT NULL,
    flavour TEXT NOT NULL,
    UNIQUE(material,slot)
);
CREATE TABLE design_encounters (
    design_id TEXT NOT NULL REFERENCES card_designs,
    encounter_id TEXT NOT NULL REFERENCES encounters,
    PRIMARY KEY(design_id,encounter_id)
);
CREATE TABLE card_copies (
    copy_id TEXT PRIMARY KEY NOT NULL,
    design_id TEXT NOT NULL REFERENCES card_designs,
    owner_id TEXT NOT NULL REFERENCES players,
    obtained_at TEXT NOT NULL,
    packId TEXT NOT NULL REFERENCES packs,
    slot INTEGER NOT NULL,
    UNIQUE(packId,slot)
);
CREATE INDEX owner_inventory ON card_copies(owner_id,design_id);
CREATE TABLE design_assets (
    design_id TEXT PRIMARY KEY NOT NULL REFERENCES card_designs,
    asset TEXT NOT NULL
);
CREATE TABLE item_designs (
    item_id TEXT PRIMARY KEY NOT NULL,
    design_id TEXT NOT NULL REFERENCES card_designs
);
ALTER TABLE packs ADD COLUMN event TEXT;
ALTER TABLE packs ADD COLUMN fixed_design TEXT REFERENCES card_designs;
ALTER TABLE drops ADD COLUMN encounter_id TEXT REFERENCES encounters;
-- Python loads the keyed catalogue and migrates legacy rows in this transaction.
CREATE TRIGGER freeze_pack_design BEFORE UPDATE OF fixed_design ON packs
WHEN NEW.fixed_design IS NOT OLD.fixed_design BEGIN
    SELECT RAISE(ABORT,'Issued item rewards cannot be changed');
END;
CREATE TRIGGER freeze_design_id BEFORE UPDATE OF design_id,number,slot,material ON card_designs BEGIN
    SELECT RAISE(ABORT,'Catalogue IDs and deck slots are permanent');
END;
CREATE TRIGGER freeze_encounter_id BEFORE UPDATE OF encounter_id ON encounters BEGIN
    SELECT RAISE(ABORT,'Encounter IDs are permanent');
END;
