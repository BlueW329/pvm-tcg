-- Encounter-only catalogue entry. No issued design or artwork changes.
INSERT INTO encounters VALUES ('giant-mole','Giant Mole');

-- Revision zero lives in paired_events.rules. Later revisions are append-only.
CREATE TABLE discovery_revisions (
    event TEXT NOT NULL REFERENCES paired_events,
    revision INTEGER NOT NULL,
    effective TEXT NOT NULL,
    created TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES players,
    reason TEXT NOT NULL,
    rules TEXT NOT NULL CHECK(json_valid(rules)),
    PRIMARY KEY(event, revision),
    UNIQUE(event, effective)
);
CREATE TABLE discovery_draws (
    sequence INTEGER PRIMARY KEY,
    pack TEXT UNIQUE NOT NULL REFERENCES paired_awards(personal),
    event TEXT NOT NULL REFERENCES paired_events,
    player TEXT NOT NULL REFERENCES players,
    boss TEXT NOT NULL REFERENCES encounters,
    revision INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    details TEXT NOT NULL CHECK(json_valid(details)),
    UNIQUE(event, player, boss, ordinal)
);
CREATE INDEX paired_by_team ON paired_awards(event,team);
