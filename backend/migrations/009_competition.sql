CREATE TABLE competition_admins (
    playerId TEXT PRIMARY KEY NOT NULL REFERENCES players
);
CREATE TABLE competition_bans (
    id INTEGER PRIMARY KEY,
    starts TEXT NOT NULL, ends TEXT NOT NULL, event TEXT NOT NULL,
    playerId TEXT NOT NULL REFERENCES players,
    actor TEXT NOT NULL REFERENCES players,
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
    created TEXT NOT NULL,
    CHECK(starts<ends AND playerId<>actor),
    UNIQUE(playerId,starts,ends)
);
-- Log subsequent imports too, so another sync cannot bring a banned award back.
CREATE TRIGGER reject_late_award AFTER INSERT ON packs BEGIN
    INSERT INTO award_reversals(packId,actor,teamId,reversedAt,reason)
    SELECT NEW.id,b.actor,m.teamId,strftime('%Y-%m-%dT%H:%M:%fZ','now'),b.reason
    FROM competition_bans b JOIN players m ON m.id=b.playerId
    WHERE b.playerId=NEW.playerId AND NEW.earnedAt>=b.starts AND NEW.earnedAt<b.ends
    ORDER BY b.id LIMIT 1;
END;

-- Each swap has exactly two physical copy IDs. Original collector never changes.
CREATE TABLE trade_swaps (
    id INTEGER PRIMARY KEY,
    starts TEXT NOT NULL, ends TEXT NOT NULL,
    a TEXT NOT NULL REFERENCES players, b TEXT NOT NULL REFERENCES players,
    x TEXT NOT NULL REFERENCES card_copies, y TEXT NOT NULL REFERENCES card_copies,
    created TEXT NOT NULL,
    CHECK(a<>b AND x<>y AND starts<ends)
);
CREATE TABLE trade_undo (
    tradeId INTEGER PRIMARY KEY REFERENCES trade_swaps,
    banId INTEGER REFERENCES competition_bans,
    reversedPack TEXT REFERENCES award_reversals,
    created TEXT NOT NULL,
    CHECK((banId IS NULL)<>(reversedPack IS NULL))
);
CREATE TABLE trade_credits (
    tradeId INTEGER NOT NULL REFERENCES trade_undo,
    playerId TEXT NOT NULL REFERENCES players,
    PRIMARY KEY(tradeId,playerId)
);
CREATE VIEW live_swaps AS SELECT s.* FROM trade_swaps s
    WHERE NOT EXISTS (SELECT 1 FROM trade_undo u WHERE u.tradeId=s.id);
CREATE VIEW held_cards AS
    WITH moves AS (
        SELECT id,x AS copy,b AS holder FROM live_swaps
        UNION ALL SELECT id,y,a FROM live_swaps
    ), latest AS (
        SELECT copy,holder,row_number() OVER (PARTITION BY copy ORDER BY id DESC) AS position FROM moves
    )
    SELECT c.*,c.rowid AS sequence,coalesce(l.holder,c.owner_id) AS holder
    FROM card_copies c LEFT JOIN latest l ON l.copy=c.copy_id AND l.position=1;
