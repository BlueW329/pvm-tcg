CREATE TABLE discord_identities (
    discord_id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE REFERENCES accounts(username),
    linked_at INTEGER NOT NULL,
    last_login INTEGER NOT NULL,
    discord_only INTEGER NOT NULL CHECK(discord_only IN (0,1))
);
CREATE TABLE discord_flows (
    state_hash TEXT PRIMARY KEY NOT NULL,
    browser_hash TEXT NOT NULL,
    link_session TEXT,
    expires INTEGER NOT NULL
);
CREATE TABLE discord_handoffs (
    digest TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL REFERENCES accounts(username),
    expires INTEGER NOT NULL
);
