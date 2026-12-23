-- Keep earlier rehearsals on their original rules.
DROP TRIGGER paired_league;
CREATE TRIGGER paired_league AFTER INSERT ON paired_events BEGIN
    INSERT INTO leagues SELECT id,'{"scoring":"league-v1","hours":72,"tokens":3,"cap":12,"refundHours":72,"exhaustAll":true}',creator,created
    FROM events WHERE id=NEW.event;
END;
