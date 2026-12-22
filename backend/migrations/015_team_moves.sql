-- Record transaction order as well as UTC time. Multiple actions can share
-- a second. Existing moves have only their audit timestamps to work with.
ALTER TABLE event_moves ADD COLUMN lastPack INTEGER;
ALTER TABLE event_moves ADD COLUMN lastSwap INTEGER;
ALTER TABLE team_moves ADD COLUMN lastPack INTEGER;
ALTER TABLE team_moves ADD COLUMN lastSwap INTEGER;
CREATE INDEX event_transfer ON event_moves(eventId,playerId,id DESC) WHERE fromTeam IS NOT NULL;
CREATE INDEX legacy_transfer ON team_moves(playerId,id DESC);

CREATE TRIGGER event_transfer_order AFTER INSERT ON event_moves WHEN NEW.fromTeam IS NOT NULL
BEGIN
    UPDATE event_moves SET lastPack=coalesce((SELECT max(rowid) FROM packs),0),
                           lastSwap=coalesce((SELECT max(id) FROM trade_swaps),0)
    WHERE id=NEW.id;
END;
CREATE TRIGGER legacy_transfer_order AFTER INSERT ON team_moves
BEGIN
    UPDATE team_moves SET lastPack=coalesce((SELECT max(rowid) FROM packs),0),
                          lastSwap=coalesce((SELECT max(id) FROM trade_swaps),0)
    WHERE id=NEW.id;
END;
