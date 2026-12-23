-- Installed art is shared across events. Remember only revisions already
-- published so a later sealed event cannot hide them or expose replacements.
CREATE TABLE released_joker_art (
    design_id TEXT PRIMARY KEY REFERENCES card_designs,
    asset TEXT NOT NULL,
    flavour TEXT
);
CREATE VIEW current_joker_art AS
    SELECT d.design_id, a.asset, d.flavour FROM card_designs d
    JOIN design_assets a USING(design_id) WHERE d.kind='joker';

INSERT INTO released_joker_art SELECT * FROM current_joker_art
WHERE EXISTS (SELECT 1 FROM joker_releases)
AND NOT EXISTS (SELECT event FROM collector_events EXCEPT SELECT event FROM joker_releases);
