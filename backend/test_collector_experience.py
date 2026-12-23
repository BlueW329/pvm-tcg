"""End-to-end verification of sealed Jokers, spoiler-free team binders,
card exhaustion, Stage 6 scoring, cosmetic finishes and disk-backed assets.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import catalogue, discovery, finishes, test_paired
from backend.accounts import verified_character
from backend.collection import MIGRATIONS, Collection
from backend.economy import FACES, JOKERS, SET, STANDARD, evaluate_stage6
from backend.local import FIXTURE, make_app, seed
from backend.recovery import snapshot, verify
from backend.settle_league import settle


class CollectorExperienceTests(TestCase):
    restart = test_paired.Paired.restart
    link = test_paired.Paired.link
    upload = test_paired.Paired.upload
    decide = test_paired.Paired.decide
    player = test_paired.Paired.player
    move = test_paired.Paired.move

    def setUp(self):
        test_paired.Paired.setUp(self)
        self.partner = self.link(333, "Partner")
        self.rival = self.admin
        self.partner["X-PvM-Event"] = self.eventId
        with patch("backend.events.now", return_value="2089-12-30T00:00:00Z"):
            self.client.post(f"events/{self.eventId}/register", headers=self.partner,
                             json={"answers": {}}).raise_for_status()
        self.partner_id = self.player(self.partner)
        self.rival_id = self.player(self.admin)
        self.move(None, "Red", 0, True, self.pid)
        self.move(None, "Red", 0, False, self.partner_id)
        self.move(None, "Blue", 0, True, self.rival_id)
        self.client.post("league", headers=self.admin,
                         json=dict(action="role", round=1, player=self.pid, grant=True)).raise_for_status()
        self.client.post("league", headers=self.admin,
                         json=dict(action="role", round=1, player=self.rival_id, grant=True)).raise_for_status()
        self._seq = 0

    def award_cards(self, rsn, designs, paths=None):
        self._seq += 1
        drop = dict(
            FIXTURE["drop"],
            characterId=verified_character(self.store, rsn),
            sourceId=f"ce-{self._seq}",
            occurredAt=self.clock.return_value,
            receivedAt=self.clock.return_value,
        )
        paths = paths or (["native"] * len(designs))
        with patch("backend.discovery.reward", return_value=(list(designs), paths)):
            return self.store.accept(drop, evidence="fixture", rule="standard-v1",
                                     encounter_id="tzkal-zuk")["id"]

    def test_sealed_joker_concealment_gameplay_lock_and_idempotent_release(self):
        secret_joker = "base-265"
        secret_punchline = "Forgot freedom during bleed mechanic"
        asset_file = self.root / "joker.design.json"
        img = "data:image/png;base64,AA=="
        joker_meta = SET["designs"][secret_joker]
        asset_file.write_text(json.dumps(dict(
            format="pvm-design-1",
            designId=secret_joker,
            frame="Prismatic",
            layout="window",
            fields=dict(rank=joker_meta["rank"], suit=joker_meta["suit"],
                        number=str(joker_meta["number"]), flavour=secret_punchline),
            front=img, thumb=img, back=img,
        )))
        self.assertEqual(catalogue.install(self.store, asset_file), secret_joker)

        # 4-card spotlight pull: 3 ordinary Aces + 1 secret Prismatic Joker.
        aces = [STANDARD[14, s, 0] for s in list(SET["suits"])[:3]]
        fourth_ace = STANDARD[14, list(SET["suits"])[3], 0]
        pack_id = self.award_cards("Hero", aces + [secret_joker], ["native", "native", "native", "joker"])
        extra_pack = self.award_cards("Hero", [fourth_ace, "base-010", "base-011"])
        rival_pack = self.award_cards("Lead", ["base-005", "base-006", "base-007"])

        # Open personal packs so spoiler hiding does not mask the sealed Joker.
        opened = self.client.post(f"packs/{pack_id}/open", headers=self.hero).raise_for_status().json()
        self.client.post(f"packs/{extra_pack}/open", headers=self.hero).raise_for_status()
        self.client.post(f"packs/{rival_pack}/open", headers=self.rival).raise_for_status()

        # 3 ordinary cards reveal normally; 4th Joker is sealed and scrubbed of all identity.
        self.assertEqual([c["designId"] for c in opened["copies"][:3]], aces)
        self.assertTrue(all("finish" in c for c in opened["copies"][:3]))
        sealed_personal = opened["copies"][3]
        self.assertEqual(sealed_personal["designId"], "joker-sealed")
        self.assertTrue(sealed_personal["sealed"])
        self.assertNotIn("finish", sealed_personal)

        # Zero leakage across every HTTP endpoint and asset route while sealed.
        base_client = TestClient(self.client.app, base_url="https://pilot.example")
        cat_resp = base_client.get("/data/base-set.json").raise_for_status()
        self.assertNotIn(secret_punchline, cat_resp.text)
        self.assertFalse(cat_resp.json()["designs"][secret_joker].get("installed"))
        self.assertEqual(base_client.get(f"/data/designs/{secret_joker}/front").status_code, 404)

        for route, who in [
            ("binder", self.hero),
            ("team/binder", self.hero),
            ("team/binder?spoilers=true", self.admin),
            ("hiscores", self.hero),
            ("league?spoilers=true", self.hero),
            ("moderation/awards", self.admin),
            ("competition/audit", self.admin),
            ("admin/cards/" + sealed_personal["id"], self.admin),
        ]:
            resp = self.client.get(route, headers=who).raise_for_status()
            self.assertNotIn(secret_joker, resp.text, f"Leaked {secret_joker} on {route}")
            self.assertNotIn(secret_punchline, resp.text, f"Leaked punchline on {route}")

        # Audit search by encounter title must not match sealed Jokers either.
        joker_title = SET["encounters"][joker_meta["encounter_ids"][0]]
        self.assertEqual(
            self.client.get(f"competition/audit?q={joker_title}", headers=self.admin).json()["entries"],
            [],
        )

        # Gameplay balance lock: sealed Joker cannot be previewed, submitted, or traded prematurely.
        league_state = self.client.get("league", headers=self.hero).raise_for_status().json()
        team_sealed = next(c for c in league_state["cards"] if c.get("sealed"))
        team_aces = [c["id"] for c in league_state["cards"] if c["design"] in set(aces + [fourth_ace])]
        self.assertEqual(len(team_aces), 4)

        # Ordinary 4 Aces from the same packs ARE playable right away!
        four_eval = self.client.post("league", headers=self.hero, json=dict(
            action="preview", round=1, ids=team_aces + [next(c["id"] for c in league_state["cards"] if c["design"] == "base-010")])).raise_for_status().json()
        self.assertEqual(four_eval["label"], "Four of a kind")

        # Including the sealed Joker is blocked on preview, submit, and trade offer/request.
        for act in ("preview", "submit"):
            r = self.client.post("league", headers=self.hero, json=dict(
                action=act, round=1, ids=team_aces + [team_sealed["id"]]))
            self.assertEqual(r.status_code, 409)
            self.assertIn("Sealed Jokers cannot be played", r.json()["detail"])

        r_offer = self.client.post("league", headers=self.hero, json=dict(
            action="offer", round=1, ids=[team_sealed["id"]], target="Blue", want="base-005"))
        self.assertEqual(r_offer.status_code, 409)
        self.assertIn("Sealed Jokers cannot be traded", r_offer.json()["detail"])

        r_want = self.client.post("league", headers=self.hero, json=dict(
            action="offer", round=1, ids=[team_aces[0]], target="Blue", want=secret_joker))
        self.assertEqual(r_want.status_code, 409)
        self.assertIn("Sealed Jokers cannot be traded", r_want.json()["detail"])

        # Non-admin cannot release Jokers; admin release is audited and idempotent.
        rel_url = f"events/{self.eventId}/release-jokers"
        self.assertEqual(self.client.post(rel_url, headers=self.hero, json={"reason": "Try"}).status_code, 403)
        first_rel = self.client.post(rel_url, headers=self.admin,
                                     json={"reason": "Week 2 reveal"}).raise_for_status().json()
        self.assertTrue(first_rel["jokersReleased"])
        self.assertFalse(first_rel["alreadyReleased"])
        second_rel = self.client.post(rel_url, headers=self.admin,
                                      json={"reason": "Duplicate click"}).raise_for_status().json()
        self.assertTrue(second_rel["alreadyReleased"])
        self.assertEqual(second_rel["releasedAt"], first_rel["releasedAt"])

        audit_rel = self.client.get("competition/audit?kind=release", headers=self.admin).raise_for_status().json()
        self.assertEqual(len(audit_rel["entries"]), 1)
        self.assertEqual(audit_rel["entries"][0]["reason"], "Week 2 reveal")

        # Now the exact frozen base-265 identity, custom punchline, asset, and 5-of-a-kind play unlock!
        cat_after = base_client.get("/data/base-set.json").raise_for_status().json()
        self.assertTrue(cat_after["designs"][secret_joker]["installed"])
        self.assertEqual(cat_after["designs"][secret_joker]["flavour"], secret_punchline)
        rev = cat_after["designs"][secret_joker]["assetRev"]
        img_resp = base_client.get(f"/data/designs/{secret_joker}/front?v={rev}").raise_for_status()
        self.assertEqual(img_resp.content, b"\0")
        self.assertIn("immutable", img_resp.headers["cache-control"])
        self.assertEqual(
            base_client.get(f"/data/designs/{secret_joker}/front?v={rev}",
                            headers={"If-None-Match": img_resp.headers["etag"]}).status_code,
            304,
        )

        # A concurrent sealed event keeps public art visible, but new captions
        # and revisions stay private until the next release.
        with patch("backend.collector.any_jokers_sealed", return_value=True):
            self.assertEqual(base_client.get(f"/data/designs/{secret_joker}/front").status_code, 200)
            with self.store.connect(write=True) as db:
                db.execute("UPDATE card_designs SET flavour='unreleased' WHERE design_id=?", (secret_joker,))
            self.assertNotIn("unreleased", base_client.get("/data/base-set.json").text)
            self.assertEqual(base_client.get(f"/data/designs/{secret_joker}/front").status_code, 404)

        personal_after = self.client.get("binder", headers=self.hero).raise_for_status().json()
        self.assertIn(secret_joker, [c["designId"] for c in personal_after["copies"]])
        five_eval = self.client.post("league", headers=self.hero, json=dict(
            action="preview", round=1, ids=team_aces + [team_sealed["id"]])).raise_for_status().json()
        self.assertEqual(five_eval["label"], "Five of a kind")
        self.assertEqual(five_eval["material"], "Bronze")
        self.assertGreater(five_eval["value"], four_eval["value"])
        verify(self.path)

    def test_spoiler_free_team_binder_duplicate_design_and_captain_view(self):
        # Hero and Partner both earn base-010; Partner also earns base-020. Neither opens yet.
        hero_pack = self.award_cards("Hero", ["base-010", "base-011", "base-012"])
        partner_pack = self.award_cards("Partner", ["base-010", "base-020", "base-021"])

        # Hero must NOT see base-011 or base-012 (own unopened), MUST see Partner's base-010 & base-020!
        hero_team = self.client.get("team/binder", headers=self.hero).raise_for_status().json()
        self.assertEqual([c["designId"] for c in hero_team["copies"]], ["base-010", "base-020", "base-021"])
        self.assertEqual(hero_team["hiddenCount"], 3)
        self.assertEqual(hero_team["actualStandardDesigns"], 5)

        # Partner (not a captain) sees Hero's base-010, base-011, base-012, and hides Partner's own 3!
        partner_team = self.client.get("team/binder", headers=self.partner).raise_for_status().json()
        self.assertEqual([c["designId"] for c in partner_team["copies"]], ["base-010", "base-011", "base-012"])
        self.assertEqual(partner_team["hiddenCount"], 3)
        # Non-captain requesting ?spoilers=true is ignored.
        self.assertEqual(
            self.client.get("team/binder?spoilers=true", headers=self.partner).json()["hiddenCount"],
            3,
        )

        # Recent pulls on Hiscores omits viewer's own unopened pack while keeping true team total (5).
        scores = self.client.get("hiscores", headers=self.hero).raise_for_status().json()
        red_row = next(t for t in scores["teams"] if t["team"] == "Red")
        self.assertEqual(sum(red_row["slots"]), 5)
        self.assertTrue(all(p["collector"] == "Partner" for p in scores["recentPulls"]))

        # League hides Hero's 3 unopened copies by default, and reveals them when Captain passes ?spoilers=true.
        default_league = self.client.get("league", headers=self.hero).raise_for_status().json()
        self.assertEqual(len(default_league["cards"]), 3)
        self.assertEqual(default_league["hiddenCount"], 3)
        spoiler_league = self.client.get("league?spoilers=true", headers=self.hero).raise_for_status().json()
        self.assertEqual(len(spoiler_league["cards"]), 6)
        self.assertTrue(spoiler_league["spoilers"])

        # Opening Hero's personal pack reveals Hero's copies without duplication.
        self.client.post(f"packs/{hero_pack}/open", headers=self.hero).raise_for_status()
        after_open = self.client.get("team/binder", headers=self.hero).raise_for_status().json()
        self.assertEqual(after_open["hiddenCount"], 0)
        self.assertEqual(len(after_open["copies"]), 6)
        self.assertEqual(after_open["standardDesigns"], 5)
        self.client.post(f"packs/{partner_pack}/open", headers=self.partner).raise_for_status()
        verify(self.path)

    def test_stage6_exhaustion_retires_floor_and_blocks_replay_reforge_and_trade(self):
        # Legacy collector preview events retain their original band rules.
        with self.store.connect(write=True) as db:
            db.execute("UPDATE leagues SET rules=? WHERE event=?",
                       (json.dumps(dict(hours=72, tokens=2)), self.eventId))
        # Give Red 3 identical Dragon/Rune cards + Bronze cards, and Blue some Bronze cards.
        rune_triple = [STANDARD[13, "Spades", 3]] * 3
        rune_pair = [STANDARD[13, "Hearts", 3], STANDARD[13, "Diamonds", 3], STANDARD[12, "Spades", 3]]
        bronze_cards = [STANDARD[2, "Clubs", 0], STANDARD[2, "Hearts", 0], STANDARD[3, "Spades", 0]]
        for designs in (rune_triple, rune_pair, bronze_cards):
            pid = self.award_cards("Hero", designs)
            self.client.post(f"packs/{pid}/open", headers=self.hero).raise_for_status()
        r_pack = self.award_cards("Lead", [STANDARD[13, "Spades", 3], STANDARD[4, "Clubs", 0], STANDARD[5, "Clubs", 0]])
        self.client.post(f"packs/{r_pack}/open", headers=self.rival).raise_for_status()

        state = self.client.get("league", headers=self.hero).raise_for_status().json()
        self.assertEqual(state["totalRounds"], 5)
        self.assertIsNotNone(state["suggestedHand"])
        by_design = {}
        for c in state["cards"]:
            by_design.setdefault(c["design"], []).append(c["id"])

        strong_hand = [
            by_design[STANDARD[13, "Spades", 3]][0],
            by_design[STANDARD[13, "Hearts", 3]][0],
            by_design[STANDARD[13, "Diamonds", 3]][0],
        ]
        # Drafting and withdrawing in Round 1 does NOT exhaust cards.
        self.client.post("league", headers=self.hero,
                         json=dict(action="submit", round=1, ids=strong_hand)).raise_for_status()
        self.client.post("league", headers=self.hero,
                         json=dict(action="withdraw", round=1)).raise_for_status()
        mid = self.client.get("league", headers=self.hero).json()
        self.assertFalse(any(c["exhausted"] for c in mid["cards"]))

        # Re-submit strong Rune 3-of-a-kind in Round 1 and advance past the 72h deadline into Round 2.
        self.client.post("league", headers=self.hero,
                         json=dict(action="submit", round=1, ids=strong_hand)).raise_for_status()
        self.clock.return_value = "2090-01-04T01:00:00Z"  # Round 2 (Day 3+)
        r2 = self.client.get("league", headers=self.hero).raise_for_status().json()
        self.assertEqual(r2["round"], 2)
        self.assertEqual(len(r2["history"]), 1)
        r1_pts = r2["history"][0]["points"]
        self.assertGreaterEqual(r1_pts, 45)  # Rune band (45-75)

        # Exhausted copies remain in Team Binder and retain full tier-weighted binder points!
        tb = self.client.get("team/binder", headers=self.hero).raise_for_status().json()
        exhausted_in_binder = [c for c in tb["copies"] if c.get("exhausted") == 1]
        self.assertEqual({c["id"] for c in exhausted_in_binder}, set(strong_hand))
        red_standing = next(s for s in r2["standings"] if s["team"] == "Red")
        # 4 Rune designs (4*6=24) + 3 Bronze designs (3*1=3) = 27 binder points
        self.assertEqual(red_standing["binder"], 27)
        self.assertEqual(red_standing["total"], 27 + r1_pts)

        # Exhausted copy CANNOT be played again, CANNOT be reforged, and CANNOT be traded (offer or accept)!
        rep = self.client.post("league", headers=self.hero,
                               json=dict(action="submit", round=2, ids=[strong_hand[0]]))
        self.assertEqual(rep.status_code, 409)
        self.assertIn("Exhausted", rep.json()["detail"])

        all_three_rune_spades = by_design[STANDARD[13, "Spades", 3]]
        forge_try = self.client.post("league", headers=self.hero, json=dict(
            action="reforge", round=2, inventory="team", recipe="targeted", ids=all_three_rune_spades))
        self.assertEqual(forge_try.status_code, 422)

        offer_try = self.client.post("league", headers=self.hero, json=dict(
            action="offer", round=2, ids=[strong_hand[0]], target="Blue", want=STANDARD[4, "Clubs", 0]))
        self.assertEqual(offer_try.status_code, 409)
        self.assertIn("Exhausted", offer_try.json()["detail"])

        # Rival offers requesting K♠ Rune; Hero CANNOT accept using the exhausted copy, CAN with an unexhausted spare!
        rival_cards = self.client.get("league", headers=self.rival).json()["cards"]
        blue_offer = self.client.post("league", headers=self.rival, json=dict(
            action="offer", round=2, ids=[rival_cards[0]["id"]], target="Red",
            want=STANDARD[13, "Spades", 3])).raise_for_status().json()["offers"][-1]
        acc_bad = self.client.post("league", headers=self.hero, json=dict(
            action="accept", round=2, offer=blue_offer["id"], ids=[strong_hand[0]]))
        self.assertEqual(acc_bad.status_code, 409)
        self.assertIn("Exhausted", acc_bad.json()["detail"])

        # Permanent floor is retired: Red CAN submit a weaker Bronze Pair in Round 2!
        weak_pair = [
            by_design[STANDARD[2, "Clubs", 0]][0],
            by_design[STANDARD[2, "Hearts", 0]][0],
        ]
        self.client.post("league", headers=self.hero,
                         json=dict(action="submit", round=2, ids=weak_pair)).raise_for_status()

        # Shortened final Round 5 (day 13 -> settles at day 14 end).
        self.clock.return_value = "2090-01-14T00:00:00Z"
        r5 = self.client.get("league", headers=self.hero).raise_for_status().json()
        self.assertEqual(r5["round"], 5)
        self.assertEqual(r5["deadline"], self.event["end"])
        self.client.post("league", headers=self.hero, json=dict(
            action="submit", round=5, ids=[by_design[STANDARD[3, "Spades", 0]][0]])).raise_for_status()
        self.clock.return_value = self.event["end"]
        self.assertEqual(settle(self.store), 1)
        ended = self.client.get("league", headers=self.hero).raise_for_status().json()
        self.assertEqual(len(ended["history"]), 3)
        verify(self.path)

    def test_finishes_variations_reversal_disk_assets_and_migration_safety(self):
        # 17 Bronze full-art chase faces: 4 Aces, 4 Kings, 4 Queens, 4 Jacks, and 7 of Hearts.
        self.assertEqual(len(finishes.BRONZE_FULL_ART), 17)
        self.assertIn(STANDARD[7, "Hearts", 0], finishes.BRONZE_FULL_ART)
        chase_design = STANDARD[14, "Hearts", 0]
        self.assertEqual(finishes.variant_total(chase_design), 15)
        self.assertEqual(finishes.variant_total(STANDARD[2, "Clubs", 0]), 10)

        p1 = self.award_cards("Hero", [chase_design, chase_design, chase_design])
        self.clock.return_value = "2090-01-01T10:05:00Z"
        p2 = self.award_cards("Hero", [chase_design, "base-010", "base-011"])
        open1 = self.client.post(f"packs/{p1}/open", headers=self.hero).raise_for_status().json()
        open2 = self.client.post(f"packs/{p2}/open", headers=self.hero).raise_for_status().json()

        # Reopening returns identical frozen finishes and mirrors paired team finishes.
        self.assertEqual(self.store.open_pack(self.pid, p1), open1)
        team_copies = self.client.get("team/binder", headers=self.hero).json()["copies"]
        self.assertEqual(
            [c["finish"] for c in open1["copies"]],
            [c["finish"] for c in team_copies[:3]],
        )

        # Personal reforge retains historical personal variation discovery; reversal revokes credit!
        personal_before = self.client.get("binder", headers=self.hero).json()
        seen_p1 = {c["finish"]["id"] for c in open1["copies"]}
        seen_p2 = {open2["copies"][0]["finish"]["id"]}
        self.assertEqual(
            personal_before["variations"][chase_design]["obtained"],
            len(seen_p1 | seen_p2),
        )
        self.client.post("league", headers=self.hero, json=dict(
            action="reforge", round=1, inventory="personal", recipe="targeted",
            ids=[c["id"] for c in open1["copies"]])).raise_for_status()
        after_reforge = self.client.get("binder", headers=self.hero).json()
        self.assertEqual(
            after_reforge["variations"][chase_design]["obtained"],
            len(seen_p1 | seen_p2),
        )

        # Reversing p2 removes p2's cosmetic variation credit immediately.
        self.client.post(f"moderation/awards/{p2}/reverse", headers=self.admin,
                         json={"reason": "Duplicate drop"}).raise_for_status()
        after_rev = self.client.get("binder", headers=self.hero).json()
        self.assertEqual(after_rev["variations"][chase_design]["obtained"], len(seen_p1))

        # Disk-backed card asset survives backup -> restore, and verify rejects missing blob files.
        design_path = self.root / "zuk.design.json"
        img = "data:image/png;base64,AQID"
        design_path.write_text(json.dumps(dict(
            format="pvm-design-1", designId="base-209", frame="Dragon", layout="window",
            fields=dict(rank="Ace", suit="Spades", number="209/260", flavour="Disk backed"),
            front=img, thumb=img, back=img,
        )))
        catalogue.install(self.store, design_path)
        assets_dir = catalogue.assets_path(self.path)
        self.assertTrue(assets_dir.is_dir())
        files = list(assets_dir.glob("*.png"))
        self.assertEqual(len(files), 1)  # Identical front/thumb/back deduplicate to 1 SHA-256 file!

        backup_db = self.root / "snap" / "backup.sqlite"
        snapshot(self.path, backup_db)
        self.assertTrue(catalogue.assets_path(backup_db).is_dir())
        restored = Collection(backup_db)
        self.assertEqual(restored.binder(self.pid), self.store.binder(self.pid))

        # Deleting a referenced disk asset is caught by recovery.verify().
        for f in catalogue.assets_path(backup_db).iterdir():
            f.unlink()
        with self.assertRaisesRegex(ValueError, "Missing disk-backed card asset"):
            verify(backup_db)

        # Pre-existing v18 discovery events are NOT silently opted into collector_events on migration.
        with TemporaryDirectory() as legacy_dir:
            v18_path = Path(legacy_dir) / "v18.sqlite"
            with patch("backend.collection.MIGRATIONS", MIGRATIONS[:18]):
                old_store = Collection(v18_path)
                seed(old_store)
                with old_store.connect(write=True) as db:
                    db.execute("""INSERT INTO events VALUES('old-ev','Old','2089-01-01T00:00:00Z',
                        '2089-01-02T00:00:00Z','2089-01-10T00:00:00Z','[]','player-a','2088')""")
                    db.execute("INSERT INTO paired_events VALUES('old-ev',?)",
                               (json.dumps(discovery.initial()),))
            upgraded = Collection(v18_path)
            with upgraded.connect() as db:
                self.assertIsNone(
                    db.execute("SELECT 1 FROM collector_events WHERE event='old-ev'").fetchone()
                )
            verify(v18_path)

    def test_upgrade_both_v19_branches_preserves_event_rules(self):
        for history in (MIGRATIONS[:19], MIGRATIONS[:20], MIGRATIONS[:18]+MIGRATIONS[20:21]):
            with self.subTest(last=history[-1]), TemporaryDirectory() as tmp:
                path = Path(tmp) / "pilot.sqlite"
                with patch("backend.collection.MIGRATIONS", history):
                    old = Collection(path)
                    seed(old)
                    with old.connect(write=True) as db:
                        db.execute("""INSERT INTO events VALUES('old','Old','2089-01-01T00:00:00Z',
                            '2089-01-02T00:00:00Z','2089-01-10T00:00:00Z','[]','player-a','2088')""")
                        db.execute("INSERT INTO paired_events VALUES('old',?)", (json.dumps(discovery.initial()),))
                        rules = db.execute("SELECT rules FROM leagues WHERE event='old'").fetchone()[0]
                Collection(path)
                with Collection(path).connect() as db:
                    self.assertEqual(db.execute("SELECT rules FROM leagues WHERE event='old'").fetchone()[0], rules)
                    self.assertEqual(db.execute("SELECT count(*) FROM collector_events").fetchone()[0],
                                     int(history[-1].startswith("021_")))
                    self.assertEqual(db.execute("SELECT count(*) FROM token_spends").fetchone()[0], 0)
                snapshot(path, Path(tmp) / "backup.sqlite")
