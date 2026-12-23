-- Keep decisions in the same transaction as registrations and corrections.
-- The team database receives the resulting copy positions via paired.flush.
INSERT INTO leagues(event,rules,actor,created)
SELECT e.id,'{"hours":72,"tokens":2}',e.creator,e.created
FROM events e JOIN paired_events p ON p.event=e.id;
CREATE TRIGGER paired_league AFTER INSERT ON paired_events BEGIN
    INSERT INTO leagues SELECT id,'{"hours":72,"tokens":2}',creator,created
    FROM events WHERE id=NEW.event;
END;

CREATE TABLE team_offers (
    id INTEGER PRIMARY KEY, event TEXT NOT NULL REFERENCES paired_events,
    src TEXT NOT NULL, dst TEXT NOT NULL, proposer TEXT NOT NULL REFERENCES players,
    offered TEXT NOT NULL, design TEXT NOT NULL, want TEXT NOT NULL,
    created TEXT NOT NULL, expires TEXT NOT NULL, responder TEXT REFERENCES players,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','accepted','expired','cancelled','rejected','reversed')),
    FOREIGN KEY(event,src) REFERENCES event_teams(eventId,name),
    FOREIGN KEY(event,dst) REFERENCES event_teams(eventId,name), CHECK(src<>dst)
);
CREATE UNIQUE INDEX one_offer ON team_offers(offered) WHERE status='open';
CREATE INDEX offer_window ON team_offers(event,status);

CREATE TABLE team_actions (
    id INTEGER PRIMARY KEY, event TEXT NOT NULL REFERENCES paired_events,
    actor TEXT NOT NULL REFERENCES players, created TEXT NOT NULL,
    src TEXT NOT NULL, dst TEXT, offer INTEGER UNIQUE REFERENCES team_offers,
    inputs TEXT NOT NULL CHECK(json_valid(inputs)), output TEXT UNIQUE, design TEXT REFERENCES card_designs,
    recipe TEXT, undone TEXT, moderator TEXT REFERENCES players, reason TEXT,
    FOREIGN KEY(event,src) REFERENCES event_teams(eventId,name),
    FOREIGN KEY(event,dst) REFERENCES event_teams(eventId,name),
    CHECK((offer IS NOT NULL AND dst IS NOT NULL AND json_array_length(inputs)=2 AND output IS NULL)
       OR (offer IS NULL AND recipe IN ('targeted','random') AND output IS NOT NULL AND design IS NOT NULL))
);
CREATE INDEX action_order ON team_actions(event,id);
CREATE TABLE pending_positions(event TEXT PRIMARY KEY REFERENCES paired_events);
CREATE TRIGGER publish_action AFTER INSERT ON team_actions BEGIN
    INSERT OR IGNORE INTO pending_positions VALUES(NEW.event);
END;
CREATE TRIGGER publish_correction AFTER UPDATE OF undone ON team_actions BEGIN
    INSERT OR IGNORE INTO pending_positions VALUES(NEW.event);
END;
-- A spent input has a NULL holder. Keep reversed outputs addressable for inspection.
CREATE VIEW team_positions AS
WITH changes AS (
    SELECT a.event,a.id,j.value AS uid,
           CASE WHEN a.offer IS NULL THEN NULL WHEN j.key=0 THEN a.dst ELSE a.src END AS holder,
           a.output AS consumed
    FROM team_actions a,json_each(a.inputs) j WHERE a.undone IS NULL
    UNION ALL
    SELECT event,id,output,CASE WHEN undone IS NULL THEN src END,NULL
    FROM team_actions WHERE output IS NOT NULL
), ordered AS (
    SELECT *,row_number() OVER (PARTITION BY uid ORDER BY id DESC) AS priority FROM changes
)
SELECT event,uid,holder,consumed FROM ordered WHERE priority=1;
