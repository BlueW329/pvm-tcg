-- The sequence namespace belongs only to the fixture adapter.
CREATE TABLE fixture_sync (
    characterId TEXT PRIMARY KEY NOT NULL REFERENCES characters(id),
    nextCheck INTEGER NOT NULL,
    report TEXT NOT NULL
);
CREATE TABLE fixture_receipts (
    characterId TEXT NOT NULL REFERENCES characters(id),
    seq INTEGER NOT NULL CHECK(seq>0),
    packId TEXT NOT NULL UNIQUE REFERENCES packs(id),
    PRIMARY KEY(characterId,seq)
);
