"""Persistent collection operations. Each request owns its SQLite connection."""
import sqlite3
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend.team_cards import team_eligible
from backend.draws import pack_design
from backend import catalogue, collector, finishes, paired


MIGRATIONS = (
    "001_collection.sql", "002_pack_earned_at.sql", "003_accounts.sql",
    "004_draw_seeds.sql", "005_catalogue.sql", "006_moderation.sql", "007_fixture_sync.sql",
    "008_discord.sql", "009_competition.sql", "010_ownership.sql", "011_events.sql", "012_evidence.sql", "013_league.sql", "014_reforge.sql",
    "015_team_moves.sql", "016_paired.sql", "017_team_actions.sql", "018_discovery.sql", "019_scoring.sql",
    "020_exhaustion.sql", "021_collector_experience.sql", "022_released_art.sql",
)


class OutsideRoster(ValueError):
    """The source record belongs to a nonparticipant during a web competition."""


class Collection:
    def __init__(self, path):
        self.path = path
        self.pairing = len(MIGRATIONS) >= 16
        with self.connect(write=True, startup=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not 0 <= version <= len(MIGRATIONS):
                raise RuntimeError(f"Unknown database version {version}")
            # The collector preview shipped a different v19. Install missing
            # scoring tables and the current creation trigger atomically, keeping
            # existing collector events and their frozen league rules intact.
            preview = version in (19, 20) and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='collector_events'").fetchone()
            if preview and not db.execute("SELECT 1 FROM sqlite_master WHERE name='token_spends'").fetchone():
                version = 18
            for index in range(version, len(MIGRATIONS)):
                migration = Path(__file__).parent / "migrations" / MIGRATIONS[index]
                # autocommit=True keeps the explicit BEGIN across executescript.
                if not (preview and migration.name == "021_collector_experience.sql"):
                    db.executescript(migration.read_text(encoding="utf-8"))
                if MIGRATIONS[index] == "005_catalogue.sql":
                    catalogue.migrate(db)
                db.execute(f"PRAGMA user_version={index + 1}")
            if version >= 5:
                catalogue.sync(db)

    @contextmanager
    def connect(self, *, write=False, startup=False):
        db = sqlite3.connect(self.path, autocommit=True, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if startup:
                db.execute("PRAGMA journal_mode=WAL")
            # Obtain the writer lock before checking an award or opened state.
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.execute("COMMIT")
            if write and self.pairing:
                paired.flush(db, self.path, startup=startup, wal=True)
        finally:
            db.close()  # Rolls back an unfinished transaction on errors.

    def accept(self, drop, *, evidence, rule, encounter_id=None, event=None, transaction=None):
        """Trusted adapter input only. This rule awards one pack per drop."""
        with (self.connect(write=True) if transaction is None else nullcontext(transaction)) as db:
            if encounter_id is None and rule != "mapped-v1":
                encounter_id = "tzkal-zuk"
            db.execute("""
                INSERT INTO drops(source,sourceId,characterId,itemId,quantity,encounter,
                                  occurredAt,receivedAt,evidence,encounter_id)
                VALUES(:source,:sourceId,:characterId,:itemId,:quantity,:encounter,
                       :occurredAt,:receivedAt,:evidence,:encounter_id)
                ON CONFLICT(source,sourceId) DO NOTHING
            """, {**drop, "evidence": evidence, "encounter_id": encounter_id})
            row = db.execute("""
                SELECT d.*, c.playerId FROM drops d JOIN characters c ON c.id=d.characterId
                WHERE source=:source AND sourceId=:sourceId
            """, drop).fetchone()
            if (encounter_id and row["encounter_id"] != encounter_id) or any(
                    row[k] != v for k, v in drop.items() if k not in ("receivedAt", "encounter")):
                raise ValueError("Source identity reused for a different drop")
            key = f"single-drop/{row['id']}"
            prior = db.execute("SELECT id FROM packs WHERE awardKey=?", (key,)).fetchone()
            if prior:
                return self._pack(db, prior["id"])
            mapped = db.execute("SELECT design_id FROM item_designs WHERE item_id=?", (row["itemId"],)).fetchone()
            if rule == "mapped-v1" and not mapped:
                raise ValueError("Unmapped item ID")
            if rule == "mapped-v1" and not encounter_id:
                # A shared Joker alone cannot identify which boss dropped the item.
                links = db.execute("""SELECT encounter_id FROM design_encounters
                                      WHERE design_id=?""", (mapped[0],)).fetchall()
                db.execute("""UPDATE drops SET encounter_id=?,encounter=? WHERE id=?""",
                           (links[0][0] if len(links) == 1 else None,
                            "Item " + row["itemId"], row["id"]))
            pack_id = uuid4().hex
            match=db.execute("""SELECT e.name,r.playerId,e.id FROM events e
                LEFT JOIN registrations r ON r.eventId=e.id AND r.playerId=?
                WHERE e.start<=? AND e.end>?""",(row["playerId"],row["occurredAt"],row["occurredAt"])).fetchone()
            if match:
                if not match[1]:
                    raise OutsideRoster("Not registered at the time of this drop")
                event=match[0]
            # A delayed sync must not shift a reward into a different spotlight.
            db.execute("""
                INSERT INTO packs(id,playerId,awardKey,rule,earnedAt,event,fixed_design) VALUES(?,?,?,?,?,?,?)
            """, (pack_id, row["playerId"], key, rule, row["occurredAt"], event,
                  mapped[0] if rule == "mapped-v1" else None))
            db.execute("INSERT INTO pack_drops VALUES(?,?)", (pack_id, row["id"]))
            dual = match and self.pairing and paired.freeze(db, match["id"], pack_id, encounter_id)
            if match and not dual and rule == "standard-v1":
                from backend.league import issue
                issue(db, pack_id, row, encounter_id)
            return self._pack(db, pack_id)

    @staticmethod
    def _pack(db, pack_id):
        row = db.execute("SELECT id,playerId,earnedAt,openedAt FROM packs WHERE id=?", (pack_id,)).fetchone()
        sources = list(db.execute("""
            SELECT drops.sourceId,drops.evidence,drops.itemId,
                   COALESCE(e.name,drops.encounter) AS boss,
                   dc.item AS claimItem,dc.reviewerName AS verifiedBy
            FROM drops JOIN pack_drops ON drops.id=dropId
            LEFT JOIN encounters e ON e.encounter_id=drops.encounter_id
            LEFT JOIN drop_claims dc ON dc.packId=pack_drops.packId
            WHERE pack_drops.packId=? ORDER BY dropId
        """, (pack_id,)))
        reversed_award = db.execute("SELECT 1 FROM award_reversals WHERE packId=?", (pack_id,)).fetchone()
        meta = {}
        if sources:
            first = sources[0]
            if first["evidence"] == "test-pack":
                meta["testTier"] = first["itemId"]
            else:
                if first["boss"]:
                    meta["encounter"] = first["boss"]
                item_label = first["claimItem"] or first["itemId"]
                if item_label and item_label != "synthetic-unique":
                    meta["dropItem"] = item_label
                if first["verifiedBy"]:
                    meta["verifiedBy"] = first["verifiedBy"]
        # Only discovery draws guarantee a three-card base or promoted fourth slot.
        # Never infer spotlight from today's rotation or expose private draw paths.
        if len(MIGRATIONS) >= 18 and (draw := db.execute("""
            SELECT d.event, json_array_length(a.designs) AS count
            FROM discovery_draws d JOIN paired_awards a ON a.personal=d.pack
            WHERE d.pack=?
        """, (pack_id,)).fetchone()):
            meta["eventId"] = draw["event"]
            meta["count"] = draw["count"]
            if draw["count"] == 4:
                meta["spotlight"] = True
        return {**row, **meta, "sourceIds": [s[0] for s in sources],
                "state": "reversed" if reversed_award else "opened" if row["openedAt"] else "pending"}

    def pending(self, player):
        with self.connect() as db:
            rows = db.execute("""
                SELECT id FROM active_packs WHERE playerId=? AND openedAt IS NULL ORDER BY earnedAt, sequence
            """, (player,))
            return [self._pack(db, row[0]) for row in rows]

    def open_pack(self, player, pack_id):
        with self.connect(write=True) as db:
            pack = db.execute("SELECT * FROM active_packs WHERE id=? AND playerId=?",
                              (pack_id, player)).fetchone()
            if not pack:
                raise LookupError("Pack not found")
            if pack["openedAt"] is None:
                import json
                frozen = db.execute("SELECT designs FROM frozen_draws WHERE pack=?", (pack_id,)).fetchone()
                designs = json.loads(frozen[0]) if frozen else [pack_design(db, pack)]
                now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                db.execute("UPDATE packs SET openedAt=? WHERE id=?", (now, pack_id))
                db.executemany("""INSERT INTO card_copies
                    (copy_id,packId,slot,design_id,owner_id,obtained_at,current_owner_id)
                    VALUES(?,?,?,?,?,?,?)""",
                    [(uuid4().hex, pack_id, slot, design, player, now, player)
                     for slot, design in enumerate(designs)])
                finishes.ensure_pack_finishes(db, pack_id, player, designs)
            receipt = self._pack(db, pack_id)
            copies = self._copies(db, "p.id=?", pack_id, history=True)
            return {"pack": receipt, "copies": copies}

    @staticmethod
    def _copies(db, condition, key, *, history=False):
        # A manual award has at most one claim per pack. The outer join preserves
        # tracker and test cards that have no human verifier.
        # Provenance follows the original collector, inventory follows the holder.
        sealed_packs = collector.sealed_personal_packs(db)
        rows = db.execute(f"""
            SELECT c.copy_id AS id,c.packId,c.design_id AS designId,c.holder AS ownerId,
                   c.obtained_at AS obtainedAt,p.earnedAt,p.openedAt,d.kind,p.event,
                   dc.id AS submissionId,dc.reviewerName AS verifiedBy,dc.reviewedAt AS verifiedAt,
                   dc.item AS dropItem, f.recipe AS reforged,
                   pf.finish_id AS finishId,pf.coverage AS finishCoverage,pf.pattern AS finishPattern,
                   pf.full_art AS finishFullArt,pf.seed AS finishSeed,pf.rule_version AS finishVersion,
                   COALESCE(v.name,c.owner_id) AS collector,
                   (SELECT CASE WHEN dr.evidence='test-pack' THEN dr.source ELSE COALESCE(e.name,dr.encounter) END
                    FROM pack_drops pd JOIN drops dr ON dr.id=pd.dropId
                    LEFT JOIN encounters e ON e.encounter_id=dr.encounter_id
                    WHERE pd.packId=p.id ORDER BY pd.dropId LIMIT 1) AS source
            FROM {"copy_history" if history else "held_cards"} c JOIN active_packs p ON p.id=c.packId
            LEFT JOIN reforges f ON f.output=c.copy_id
            LEFT JOIN drop_claims dc ON dc.packId=p.id
            LEFT JOIN pack_finishes pf ON pf.pack=p.id AND pf.slot=c.slot
            JOIN players m ON m.id=c.holder JOIN card_designs d ON d.design_id=c.design_id
            LEFT JOIN characters ch ON ch.playerId=c.owner_id AND ch.id IN (SELECT characterId FROM verified_names)
            LEFT JOIN verified_names v ON v.characterId=ch.id
            WHERE {condition} ORDER BY c.sequence
        """, key if isinstance(key,tuple) else (key,))
        result = []
        for row in rows:
            raw = dict(row)
            finish = finishes.format_row(
                raw.pop("finishId"), raw.pop("finishCoverage"), raw.pop("finishPattern"),
                raw.pop("finishFullArt"), raw.pop("finishSeed"), raw.pop("finishVersion"),
            )
            item = {k: v for k, v in raw.items()
                    if k not in ('reforged','submissionId','verifiedBy','verifiedAt','dropItem') or v is not None}
            if finish is not None:
                item["finish"] = finish
            if item["packId"] in sealed_packs and item["kind"] == "joker":
                item = collector.scrub_copy(item)
            result.append(item)
        return result

    def binder(self, player, *, team=False, event=None, spoilers=False):
        with self.connect() as db:
            condition = "m.teamId=(SELECT teamId FROM players WHERE id=?)" if team else "c.holder=?"
            extra = {}
            if team and paired.enabled(db, event):
                paired.inventory(db, self.path)
                key = event["id"]
                collector_mode = collector.enabled(db, key)
                jokers_open = collector.jokers_released(db, key)
                allow_spoilers = False
                exhausted = {}
                if collector_mode:
                    from backend.league import exhausted_uids
                    exhausted = exhausted_uids(db, event)
                    if spoilers:
                        allow_spoilers = bool(db.execute("""
                            SELECT 1 FROM competition_admins WHERE playerId=?
                            UNION ALL
                            SELECT 1 FROM league_roles lr JOIN registrations r
                                ON r.eventId=lr.event AND r.playerId=lr.player AND r.team=lr.team
                            WHERE lr.event=? AND lr.player=? LIMIT 1
                        """, (player, key, player)).fetchone())
                cards, meta = paired.binder(
                    db, event, player,
                    hide_unopened=collector_mode and not allow_spoilers,
                    conceal_jokers=not jokers_open,
                    exhausted=exhausted,
                )
                if collector_mode:
                    extra = dict(
                        hiddenCount=meta["hiddenCount"],
                        actualStandardDesigns=meta["actualStandardDesigns"],
                        actualJokerDesigns=meta["actualJokerDesigns"],
                        sealedJokers=sum(1 for c in cards if c.get("sealed")),
                        jokersReleased=jokers_open,
                        spoilers=allow_spoilers,
                    )
            elif team and event and event.get("id"):
                condition = """p.earnedAt>=? AND p.earnedAt<? AND c.holder IN (
                    SELECT r.playerId FROM registrations r JOIN registrations me ON r.eventId=me.eventId AND r.team=me.team
                    WHERE r.eventId=? AND me.playerId=? AND NOT EXISTS (
                      SELECT 1 FROM competition_bans b WHERE b.starts=? AND b.ends=? AND b.playerId IN (me.playerId,r.playerId)))"""
                condition += " AND " + team_eligible("?")
                cards=self._copies(db,condition,(event["start"],event["end"],event["id"],player,event["start"],event["end"],event["id"]))
            else:
                if team:
                    condition += " AND " + team_eligible(None)
                cards = self._copies(db, condition, player)
            def distinct(kind):
                return len({c["designId"] for c in cards if c["kind"] == kind and not c.get("sealed")})
            return {
                "copies": cards,
                "standardDesigns": distinct("standard"),
                "jokerDesigns": distinct("joker"),
                "variations": finishes.summarize_variations(db, cards, player=player, team=team),
                **extra,
            }
