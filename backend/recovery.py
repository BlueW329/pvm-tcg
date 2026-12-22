"""Private operator snapshots. Never create, seed or migrate the source database."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.collection import MIGRATIONS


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
            "drop_verifiers", "drop_claims", "drop_actions", "drop_evidence",
            "competition_admins", "competition_bans", "trade_credits", "trade_swaps", "trade_undo",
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
                WHERE pd.packId IS NULL OR p.earnedAt IS NULL OR c.playerId<>p.playerId""",
            "Pack and copy disagree": """
                SELECT 1 FROM packs p LEFT JOIN card_copies c ON c.packId=p.id
                LEFT JOIN league_rewards l ON l.pack=p.id
                WHERE (p.openedAt IS NULL)<>(c.copy_id IS NULL) OR c.owner_id<>p.playerId
                   OR c.obtained_at<>p.openedAt OR c.design_id<>p.fixed_design
                   OR (l.pack IS NULL AND c.slot<>0)
                   OR (l.pack IS NOT NULL AND p.openedAt IS NOT NULL AND
                       (c.slot<0 OR json_extract(l.designs,'$['||c.slot||']') IS NOT c.design_id
                        OR json_array_length(l.designs)<>(SELECT count(*) FROM card_copies WHERE packId=p.id)))""",
            "Invalid fixed reward": """
                SELECT 1 FROM packs WHERE rule IN ('mapped-v1','test-pack-v1') AND fixed_design IS NULL""",
            "Mismatched tracker receipt": """
                SELECT 1 FROM fixture_receipts r JOIN packs p ON p.id=r.packId
                JOIN characters c ON c.id=r.characterId WHERE p.playerId<>c.playerId""",
        }
        for error, query in checks.items():
            if db.execute(query + " LIMIT 1").fetchone():
                raise ValueError(error)
        counts = {
            "teams": "teams", "players": "players", "accounts": "accounts",
            "pending": "active_packs WHERE openedAt IS NULL",
            "copies": "card_copies c JOIN active_packs p ON p.id=c.packId",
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
    source, destination = Path(source), Path(destination)
    _require_unused(destination)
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
            report = verify(staged)
            _require_unused(destination)
            # Same-filesystem, atomic create. Unlike replace(), a racing file cannot be overwritten.
            os.link(staged, destination)
            return report
