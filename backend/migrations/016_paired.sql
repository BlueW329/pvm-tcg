-- Only events explicitly created in paired mode get a row.
CREATE TABLE paired_events (
    event TEXT PRIMARY KEY NOT NULL REFERENCES events,
    rules TEXT NOT NULL CHECK(json_valid(rules))
);
-- Frozen delivery instructions. The separate team database owns its copies.
CREATE TABLE paired_awards (
    personal TEXT PRIMARY KEY NOT NULL REFERENCES packs,
    teamPack TEXT NOT NULL UNIQUE CHECK(teamPack<>personal),
    event TEXT NOT NULL REFERENCES paired_events,
    contributor TEXT NOT NULL,
    team TEXT,
    designs TEXT NOT NULL CHECK(json_valid(designs) AND json_array_length(designs)>0),
    approved TEXT NOT NULL,
    dirty INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY(event,contributor) REFERENCES registrations(eventId,playerId),
    FOREIGN KEY(event,team) REFERENCES event_teams(eventId,name)
);
CREATE INDEX paired_by_player ON paired_awards(event,contributor);
CREATE INDEX delivery_queue ON paired_awards(dirty) WHERE dirty=1;
CREATE VIEW frozen_draws AS
    SELECT pack,designs FROM league_rewards UNION ALL SELECT personal,designs FROM paired_awards;
CREATE TRIGGER paired_reversal AFTER INSERT ON award_reversals BEGIN
    UPDATE paired_awards SET dirty=1 WHERE personal=NEW.packId;
END;
CREATE TRIGGER paired_assignment AFTER INSERT ON event_moves BEGIN
    UPDATE paired_awards SET team=CASE WHEN NEW.fromTeam IS NULL THEN NEW.toTeam END,dirty=1
    WHERE event=NEW.eventId AND contributor=NEW.playerId;
END;
CREATE TRIGGER no_personal_exchange BEFORE INSERT ON trade_swaps
WHEN EXISTS(SELECT 1 FROM card_copies c JOIN paired_awards a ON a.personal=c.packId
            WHERE c.copy_id IN (NEW.x,NEW.y))
BEGIN
    SELECT RAISE(ABORT,'Personal copies cannot be traded by teams');
END;
