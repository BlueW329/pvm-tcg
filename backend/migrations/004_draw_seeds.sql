-- A player keeps the same seed across character, team and login changes.
CREATE TABLE draw_seeds (
    playerId TEXT PRIMARY KEY NOT NULL REFERENCES players,
    seed BLOB NOT NULL CHECK(typeof(seed)='blob' AND length(seed)=32)
);
INSERT INTO draw_seeds SELECT id,randomblob(32) FROM players;
CREATE TRIGGER seed_new_player AFTER INSERT ON players BEGIN
    INSERT INTO draw_seeds VALUES(NEW.id,randomblob(32));
END;
CREATE TRIGGER immutable_draw_seed BEFORE UPDATE ON draw_seeds BEGIN
    SELECT RAISE(ABORT,'Player draw seeds cannot be changed');
END;
CREATE TRIGGER immutable_pack_rule BEFORE UPDATE OF rule ON packs
WHEN NEW.rule IS NOT OLD.rule BEGIN
    SELECT RAISE(ABORT,'Issued pack rules cannot be changed');
END;

-- The existing fixture already registered base-209.
WITH RECURSIVE numbers(n) AS (
    VALUES(1) UNION ALL SELECT n+1 FROM numbers WHERE n<260
)
INSERT INTO designs(id,setNumber,kind)
SELECT printf('base-%03d',n),n,'standard' FROM numbers
WHERE NOT EXISTS (SELECT 1 FROM designs WHERE id=printf('base-%03d',n)
                  AND setNumber=n AND kind='standard');
