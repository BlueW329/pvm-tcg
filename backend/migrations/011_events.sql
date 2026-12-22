-- Only Discord can start a session. Preserve account/player IDs and collections.
DELETE FROM sessions;
DELETE FROM discord_flows;
DELETE FROM discord_handoffs;
DELETE FROM link_requests;
ALTER TABLE accounts DROP COLUMN salt;
ALTER TABLE accounts DROP COLUMN scryptV1;
ALTER TABLE discord_flows DROP COLUMN link_session;

CREATE TABLE events (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    closes TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    questions TEXT NOT NULL CHECK(json_valid(questions)),
    creator TEXT NOT NULL REFERENCES players,
    created TEXT NOT NULL,
    CHECK(closes<=start AND start<end),
    UNIQUE(start,end)
);
CREATE TABLE event_teams (
    eventId TEXT NOT NULL REFERENCES events,
    name TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY(eventId,name)
);
CREATE TABLE registrations (
    eventId TEXT NOT NULL REFERENCES events,
    playerId TEXT NOT NULL REFERENCES players,
    answers TEXT NOT NULL CHECK(json_valid(answers)),
    submitted TEXT NOT NULL,
    team TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(eventId,playerId),
    FOREIGN KEY(eventId,team) REFERENCES event_teams(eventId,name)
);
CREATE INDEX roster_by_team ON registrations(eventId,team);
CREATE TABLE event_moves (
    id INTEGER PRIMARY KEY,
    eventId TEXT NOT NULL,
    playerId TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES players,
    fromTeam TEXT,
    toTeam TEXT NOT NULL,
    reason TEXT NOT NULL,
    created TEXT NOT NULL,
    FOREIGN KEY(eventId,playerId) REFERENCES registrations,
    FOREIGN KEY(eventId,toTeam) REFERENCES event_teams(eventId,name)
);

CREATE TABLE recovery_requests (
    username TEXT PRIMARY KEY NOT NULL REFERENCES accounts,
    target TEXT NOT NULL REFERENCES players,
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);
CREATE TABLE login_changes (
    id INTEGER PRIMARY KEY,
    actor TEXT NOT NULL REFERENCES players,
    playerId TEXT NOT NULL REFERENCES players,
    previousDiscord TEXT,
    newDiscord TEXT NOT NULL,
    reason TEXT NOT NULL,
    created TEXT NOT NULL
);
