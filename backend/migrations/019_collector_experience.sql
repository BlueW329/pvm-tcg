-- Opt newly created discovery-v1 paired events into collector-experience rules
-- (sealed Jokers, spoiler-free unopened filtering, Stage 6 scoring & exhaustion)
-- without silently altering pre-existing events on migration.
CREATE TABLE collector_events (
    event TEXT PRIMARY KEY NOT NULL REFERENCES paired_events
);

CREATE TRIGGER enable_collector_event AFTER INSERT ON paired_events
WHEN json_extract(NEW.rules, '$.version') = 'discovery-v1'
BEGIN
    INSERT OR IGNORE INTO collector_events VALUES (NEW.event);
END;

CREATE TRIGGER disable_legacy_collector_event AFTER UPDATE OF rules ON paired_events
WHEN json_extract(NEW.rules, '$.version') <> 'discovery-v1'
BEGIN
    DELETE FROM collector_events WHERE event = NEW.event;
END;

-- Event-scoped, idempotent, audited organiser release of sealed Prismatic Jokers.
CREATE TABLE joker_releases (
    event TEXT PRIMARY KEY NOT NULL REFERENCES events,
    actor TEXT NOT NULL REFERENCES players,
    releasedAt TEXT NOT NULL,
    reason TEXT NOT NULL
);

-- Frozen cosmetic finish metadata assigned once per awarded slot or forged team copy.
-- Paired personal and competitive copies mirror the slot finish from pack_finishes.
CREATE TABLE pack_finishes (
    pack TEXT NOT NULL REFERENCES packs,
    slot INTEGER NOT NULL CHECK(slot >= 0),
    finish_id TEXT NOT NULL,
    coverage TEXT NOT NULL CHECK(coverage IN ('normal','holo','reverse','full')),
    pattern TEXT NOT NULL,
    full_art INTEGER NOT NULL DEFAULT 0 CHECK(full_art IN (0, 1)),
    seed INTEGER NOT NULL CHECK(seed >= 0),
    rule_version TEXT NOT NULL,
    PRIMARY KEY (pack, slot)
);

CREATE TABLE team_finishes (
    output TEXT PRIMARY KEY NOT NULL REFERENCES team_actions(output),
    finish_id TEXT NOT NULL,
    coverage TEXT NOT NULL CHECK(coverage IN ('normal','holo','reverse','full')),
    pattern TEXT NOT NULL,
    full_art INTEGER NOT NULL DEFAULT 0 CHECK(full_art IN (0, 1)),
    seed INTEGER NOT NULL CHECK(seed >= 0),
    rule_version TEXT NOT NULL
);
