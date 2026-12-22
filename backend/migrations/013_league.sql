-- No event participates until an organiser explicitly enables it.
CREATE TABLE leagues (
    event TEXT PRIMARY KEY REFERENCES events, rules TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES players, created TEXT NOT NULL
);
CREATE TABLE league_rewards (
    pack TEXT PRIMARY KEY REFERENCES packs, event TEXT NOT NULL REFERENCES leagues,
    designs TEXT NOT NULL
);
CREATE INDEX league_by_event ON league_rewards(event);
CREATE TABLE league_roles (
    event TEXT NOT NULL REFERENCES leagues, player TEXT NOT NULL REFERENCES players,
    team TEXT NOT NULL, PRIMARY KEY(event,player)
);
CREATE TABLE league_hands (
    event TEXT NOT NULL REFERENCES leagues, round INTEGER NOT NULL, team TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES players, hand TEXT NOT NULL, points REAL,
    PRIMARY KEY(event,round,team)
);
CREATE TABLE league_offers (
    id INTEGER PRIMARY KEY, event TEXT NOT NULL REFERENCES leagues,
    src TEXT NOT NULL, dst TEXT NOT NULL, proposer TEXT NOT NULL REFERENCES players,
    owner TEXT NOT NULL, want TEXT NOT NULL, offered TEXT NOT NULL REFERENCES card_copies,
    design TEXT NOT NULL, status TEXT NOT NULL, expires TEXT NOT NULL,
    swap INTEGER REFERENCES trade_swaps, responder TEXT, created TEXT NOT NULL
);
CREATE INDEX offers_by_event ON league_offers(event,status);
