CREATE TABLE accounts (
    username TEXT PRIMARY KEY COLLATE NOCASE NOT NULL,
    salt BLOB NOT NULL,
    scryptV1 BLOB NOT NULL,
    playerId TEXT UNIQUE REFERENCES players
);
CREATE TABLE sessions (
    digest BLOB PRIMARY KEY NOT NULL,
    username TEXT NOT NULL REFERENCES accounts,
    expires INTEGER NOT NULL
);
CREATE TABLE link_requests (
    username TEXT PRIMARY KEY COLLATE NOCASE NOT NULL REFERENCES accounts,
    name TEXT COLLATE NOCASE NOT NULL,
    digest BLOB NOT NULL,
    expires INTEGER NOT NULL
);
CREATE TABLE verified_names (
    name TEXT PRIMARY KEY COLLATE NOCASE NOT NULL,
    characterId TEXT UNIQUE NOT NULL REFERENCES characters,
    verifiedAt INTEGER NOT NULL
);
CREATE TABLE auth_attempts (address TEXT NOT NULL, attemptedAt INTEGER NOT NULL);
