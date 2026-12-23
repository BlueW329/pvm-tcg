-- Keep earlier rehearsals on their original rules.
DROP TRIGGER paired_league;
CREATE TRIGGER paired_league AFTER INSERT ON paired_events BEGIN
    INSERT INTO leagues SELECT id,'{"scoring":"league-v1","hours":72,"tokens":3,"cap":12,"refundHours":72,"cooldown":1}',creator,created
    FROM events WHERE id=NEW.event;
END;

CREATE TABLE board_changes (
    id INTEGER PRIMARY KEY,
    event TEXT NOT NULL REFERENCES paired_events,
    actor TEXT NOT NULL REFERENCES players,
    created TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('hidden','positions','full')),
    breakdown INTEGER NOT NULL CHECK(breakdown IN (0,1))
);
CREATE INDEX board_by_event ON board_changes(event,id);
-- An accepted exchange spends once per side. A reversed action yields one
-- expiring credit per side, whether it originally spent a refill or a refund.
CREATE TABLE token_spends (
    action INTEGER NOT NULL REFERENCES team_actions,
    team TEXT NOT NULL,
    refund INTEGER REFERENCES team_actions,
    PRIMARY KEY(action,team),
    UNIQUE(refund,team)
);
