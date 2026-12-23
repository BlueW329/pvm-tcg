"""Private operator snapshots. Never create, seed or migrate the source database."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.collection import MIGRATIONS
from backend import catalogue, paired


def open_readonly(path):
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def verify(path):
    """Check one consistent read transaction. Reports contain aggregate counts only."""
    with closing(open_readonly(path)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA user_version").fetchone()[0] != len(MIGRATIONS):
            raise ValueError("Expected the current PvM TCG database version")
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Broken database references")
        required = {
            "collector_events", "joker_releases", "released_joker_art", "pack_finishes", "team_finishes",
            "drop_verifiers", "drop_claims", "drop_actions", "drop_evidence",
            "competition_admins", "competition_bans", "trade_credits", "trade_swaps", "trade_undo",
            "board_changes", "token_spends", "discovery_draws", "discovery_revisions", "paired_events", "paired_awards", "frozen_draws", "team_actions", "team_positions", "team_offers", "pending_positions",
            "reforges", "forge_inputs", "consumed_cards", "copy_history",
            "leagues", "league_hands", "league_roles", "league_offers", "league_rewards",
            "held_cards", "live_swaps", "team_moves", "events", "registrations", "recovery_requests", "login_changes", "event_moves", "event_teams",
            "teams", "players", "characters", "accounts", "sessions", "link_requests",
            "auth_attempts", "verified_names", "draw_seeds", "drops", "packs", "pack_drops",
            "encounters", "card_designs", "design_encounters", "card_copies", "item_designs",
            "design_assets", "team_moderators", "award_reversals", "active_packs",
            "fixture_sync", "fixture_receipts", "discord_identities", "discord_flows", "discord_handoffs",
        }
        if required.difference(row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")):
            raise ValueError("Missing PvM TCG tables or views")
        if db.execute("SELECT 1 FROM paired_events").fetchone():
            paired.attach(db, path)
            paired.check(db)
        checks = {
            "Banned award still active": """
                SELECT 1 FROM active_packs p JOIN competition_bans b ON p.playerId=b.playerId
                WHERE p.earnedAt>=b.starts AND p.earnedAt<b.ends""",
            "Current owner disagrees with ledger": """
                WITH moves AS (SELECT id,x AS copy,b AS holder FROM live_swaps
                               UNION ALL SELECT id,y,a FROM live_swaps),
                latest AS (SELECT copy,holder,row_number() OVER (PARTITION BY copy ORDER BY id DESC) AS pos FROM moves)
                SELECT 1 FROM card_copies c LEFT JOIN latest ON copy=c.copy_id AND pos=1
                WHERE c.current_owner_id IS NOT coalesce(holder,c.owner_id)""",
            # Snapshots cover database links. A deleted screenshot retains its evidence
            # row, so this check also works after intentional post-event cleanup.
            "Broken manual verification": """
                SELECT 1 FROM drop_claims dc LEFT JOIN packs p ON p.id=dc.packId
                JOIN events ev ON ev.id=dc.eventId
                WHERE NOT EXISTS(SELECT 1 FROM drop_evidence e WHERE e.claimId=dc.id)
                   OR dc.occurredAt<ev.start OR dc.occurredAt>=ev.end
                   OR (dc.status='approved' AND (p.playerId<>dc.playerId OR p.earnedAt<>dc.occurredAt
                   OR NOT EXISTS(SELECT 1 FROM pack_drops pd JOIN drops d ON d.id=pd.dropId
                       WHERE pd.packId=p.id AND d.source='Manual verification' AND d.sourceId=dc.id)))""",
            "Missing player seed": """
                SELECT 1 FROM players m LEFT JOIN draw_seeds s ON s.playerId=m.id
                WHERE s.seed IS NULL OR length(s.seed)<>32""",
            "Missing pack provenance": """
                SELECT 1 FROM packs p LEFT JOIN pack_drops pd ON pd.packId=p.id
                LEFT JOIN drops d ON d.id=pd.dropId LEFT JOIN characters c ON c.id=d.characterId
                WHERE (pd.packId IS NULL AND p.rule<>'reforge-v1') OR p.earnedAt IS NULL OR c.playerId<>p.playerId""",
            "Invalid reforge receipt": """
                SELECT 1 FROM packs p LEFT JOIN card_copies c ON c.packId=p.id
                LEFT JOIN reforges f ON f.output=c.copy_id
                LEFT JOIN league_rewards l ON l.pack=p.id
                WHERE (p.rule='reforge-v1')<>(f.output IS NOT NULL)
                   OR (p.rule='reforge-v1' AND (l.pack IS NULL OR p.fixed_design IS NOT c.design_id
                       OR p.openedAt IS NULL OR (SELECT count(*) FROM forge_inputs i
                           WHERE i.output=f.output)<>CASE f.recipe WHEN 'targeted' THEN 3 ELSE 5 END))""",
            "Invalid reforge input": """
                SELECT 1 FROM forge_inputs i JOIN card_copies c ON c.copy_id=i.ingredient
                JOIN card_copies o ON o.copy_id=i.output JOIN reforges f ON f.output=o.copy_id
                JOIN card_designs d ON d.design_id=c.design_id JOIN card_designs z ON z.design_id=o.design_id
                LEFT JOIN paired_awards a ON a.personal=c.packId LEFT JOIN league_rewards lr ON lr.pack=c.packId
                JOIN league_rewards r ON r.pack=o.packId
                WHERE coalesce(a.event,lr.event) IS NOT r.event OR EXISTS(SELECT 1 FROM reforges WHERE output=i.ingredient)
                   OR d.number>208 OR (d.number-1)/52+1<>(z.number-1)/52
                   OR (f.recipe='targeted' AND d.slot<>z.slot)
                   OR (EXISTS(SELECT 1 FROM award_reversals WHERE packId=c.packId)
                       AND NOT EXISTS(SELECT 1 FROM award_reversals WHERE packId=o.packId))""",
            "Double-spent ingredient": """
                SELECT ingredient FROM consumed_cards GROUP BY ingredient HAVING count(*)>1""",
            "Pack and copy disagree": """
                SELECT 1 FROM packs p LEFT JOIN card_copies c ON c.packId=p.id
                LEFT JOIN frozen_draws l ON l.pack=p.id
                WHERE (p.openedAt IS NULL)<>(c.copy_id IS NULL) OR c.owner_id<>p.playerId
                   OR c.obtained_at<>p.openedAt OR c.design_id<>p.fixed_design
                   OR (l.pack IS NULL AND c.slot<>0)
                   OR (l.pack IS NOT NULL AND p.openedAt IS NOT NULL AND
                       (c.slot<0 OR json_extract(l.designs,'$['||c.slot||']') IS NOT c.design_id
                        OR json_array_length(l.designs)<>(SELECT count(*) FROM card_copies WHERE packId=p.id)))""",
            "Invalid trade token ledger": """
                SELECT 1 FROM team_actions a JOIN leagues l ON l.event=a.event
                WHERE json_extract(l.rules,'$.scoring')='league-v1' AND a.offer IS NOT NULL AND (
                    (SELECT count(*) FROM token_spends s WHERE s.action=a.id AND s.team IN (a.src,a.dst))<>2
                    OR EXISTS (SELECT 1 FROM token_spends s JOIN team_actions prior ON prior.id=s.refund
                        WHERE s.action=a.id AND (prior.event<>a.event OR prior.undone IS NULL
                          OR prior.undone>a.created OR prior.id>=a.id OR prior.offer IS NULL
                          OR s.team NOT IN (prior.src,prior.dst))))""",
            "Invalid discovery receipt": """
                SELECT 1 FROM paired_awards a JOIN paired_events e ON a.event=e.event
                JOIN packs p ON p.id=a.personal
                LEFT JOIN discovery_draws d ON d.pack=a.personal
                WHERE json_extract(e.rules,'$.version')='discovery-v1' AND p.rule='standard-v1'
                  AND (d.pack IS NULL OR d.event<>a.event OR d.player<>a.contributor
                       OR json_array_length(a.designs) NOT IN (3,4)
                       OR json_array_length(a.designs)<>json_array_length(d.details,'$.paths')
                       OR d.revision<>coalesce((SELECT max(revision) FROM discovery_revisions
                          WHERE event=a.event AND effective<=p.earnedAt),0))""",
            "Invalid fixed reward": """
                SELECT 1 FROM packs WHERE rule IN ('mapped-v1','test-pack-v1') AND fixed_design IS NULL""",
            "Mismatched tracker receipt": """
                SELECT 1 FROM fixture_receipts r JOIN packs p ON p.id=r.packId
                JOIN characters c ON c.id=r.characterId WHERE p.playerId<>c.playerId""",
            "Orphaned finish slot": """
                SELECT 1 FROM pack_finishes pf JOIN packs p ON p.id=pf.pack
                LEFT JOIN frozen_draws fd ON fd.pack=p.id
                WHERE (fd.pack IS NULL AND pf.slot<>0)
                   OR (fd.pack IS NOT NULL AND pf.slot>=json_array_length(fd.designs))""",
        }
        for error, query in checks.items():
            if db.execute(query + " LIMIT 1").fetchone():
                raise ValueError(error)
        asset_dir = catalogue.assets_path(path)
        for fname in catalogue.referenced_files(db):
            if not (asset_dir / fname).is_file():
                raise ValueError("Missing disk-backed card asset")
        counts = {
            "teams": "teams", "players": "players", "accounts": "accounts",
            "pending": "active_packs WHERE openedAt IS NULL",
            "copies": "held_cards c JOIN active_packs p ON p.id=c.packId",
            "reversed": "award_reversals", "receipts": "fixture_receipts",
            "assets": "design_assets", "moderators": "team_moderators",
        }
        return {key: db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
                for key, table in counts.items()}


def _require_unused(path):
    for suffix in ("", "-wal", "-shm", "-journal"):
        if os.path.lexists(str(path) + suffix):
            raise FileExistsError(f"Choose an unused database path: {path}")


def snapshot(source, destination):
    """SQLite's online backup API includes committed WAL data. Publish only after verification."""
    import shutil
    source, destination = Path(source), Path(destination)
    _require_unused(destination)
    _require_unused(paired.team_path(destination))
    _require_unused(catalogue.assets_path(destination))
    with closing(open_readonly(source)) as live:
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as tmp:
            staged = Path(tmp) / "snapshot.sqlite"
            staged.touch(mode=0o600)
            with closing(sqlite3.connect(staged)) as db:
                live.backup(db, pages=256)
                # Publish a single portable file. Never revive sessions or verification codes.
                db.execute("PRAGMA journal_mode=DELETE")
                db.execute("PRAGMA secure_delete=ON")
                with db:
                    db.execute("DELETE FROM sessions")
                    db.execute("DELETE FROM link_requests")
                    db.execute("DELETE FROM recovery_requests")
                    db.execute("DELETE FROM discord_flows")
                    db.execute("DELETE FROM discord_handoffs")
                # Rebuild the team receipts from this exact snapshot, avoiding
                # skew from copying two live files at different instants.
                db.row_factory = sqlite3.Row
                if db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS):
                    paired.flush(db, staged, startup=True)
                asset_files = catalogue.referenced_files(db)
            if asset_files:
                src_assets = catalogue.assets_path(source)
                staged_assets = catalogue.assets_path(staged)
                staged_assets.mkdir(mode=0o700, parents=True, exist_ok=True)
                for fname in asset_files:
                    src_file = src_assets / fname
                    if not src_file.is_file():
                        raise ValueError("Missing disk-backed card asset")
                    dst_file = staged_assets / fname
                    try:
                        os.link(src_file, dst_file)
                    except OSError:
                        shutil.copy2(src_file, dst_file)
            report = verify(staged)
            _require_unused(destination)
            _require_unused(catalogue.assets_path(destination))
            # Same-filesystem, atomic create. Unlike replace(), a racing file cannot be overwritten.
            if catalogue.assets_path(staged).is_dir():
                os.rename(catalogue.assets_path(staged), catalogue.assets_path(destination))
            if paired.team_path(staged).exists():
                os.link(paired.team_path(staged), paired.team_path(destination))
            os.link(staged, destination)
            return report
