CREATE TABLE teams (id TEXT PRIMARY KEY NOT NULL);
CREATE TABLE players (
    id TEXT PRIMARY KEY NOT NULL,
    teamId TEXT NOT NULL REFERENCES teams
);
CREATE TABLE characters (
    id TEXT PRIMARY KEY NOT NULL,
    playerId TEXT NOT NULL REFERENCES players
);
CREATE TABLE designs (
    id TEXT PRIMARY KEY NOT NULL,
    setNumber INTEGER NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('standard','joker'))
);
CREATE TABLE drops (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    sourceId TEXT NOT NULL,
    characterId TEXT NOT NULL REFERENCES characters,
    itemId TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    encounter TEXT NOT NULL,
    occurredAt TEXT NOT NULL,
    receivedAt TEXT NOT NULL,
    evidence TEXT NOT NULL,
    UNIQUE (source, sourceId)
);
CREATE TABLE packs (
    id TEXT PRIMARY KEY NOT NULL,
    playerId TEXT NOT NULL REFERENCES players,
    awardKey TEXT NOT NULL UNIQUE,
    rule TEXT NOT NULL,
    openedAt TEXT
);
CREATE INDEX player_packs ON packs(playerId, openedAt);
CREATE TABLE pack_drops (
    packId TEXT NOT NULL REFERENCES packs,
    dropId INTEGER NOT NULL REFERENCES drops,
    PRIMARY KEY (packId, dropId)
);
CREATE TABLE copies (
    id TEXT PRIMARY KEY NOT NULL,
    packId TEXT NOT NULL REFERENCES packs,
    slot INTEGER NOT NULL,
    designId TEXT NOT NULL REFERENCES designs,
    UNIQUE (packId, slot)
);
