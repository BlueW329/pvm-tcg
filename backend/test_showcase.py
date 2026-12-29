"""Verify single-file offline HTML showcase export and seeded local showcase server."""
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from backend import showcase
from backend.recovery import verify


class ShowcaseTests(unittest.TestCase):
    def test_offline_html_is_self_contained(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = showcase.export_offline_html(Path(tmp) / "pvm-tcg-showcase.html")
            html = out.read_text(encoding="utf-8")
            self.assertGreater(out.stat().st_size, 300_000)
            self.assertIn('<script type="importmap">', html)
            self.assertIn("window.__PVM_OFFLINE_CATALOGUE__", html)
            self.assertIn("CLANNIE SHOWCASE TOUR", html)
            # Ensure no root-relative runtime script/stylesheet/font fetches remain
            self.assertNotIn('href="/participant/site.css"', html)
            self.assertNotIn('src="/renderer/pvm-binder.js"', html)
            self.assertNotIn("url('/renderer/cinzel.woff2')", html)
            self.assertNotIn("url(art.webp)", html)

    def test_seeded_showcase_server_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "showcase.sqlite"
            app = showcase.make_showcase_app(db_path, reset=True)
            report = verify(db_path)
            self.assertGreaterEqual(report["assets"], 5)

            with TestClient(app, base_url="http://127.0.0.1") as client:
                root_html = client.get("/").raise_for_status().text
                self.assertIn("LOCAL CLAN SHOWCASE", root_html)
                dl_html = client.get("/showcase.html").raise_for_status().text
                self.assertIn("CLANNIE SHOWCASE TOUR", dl_html)

                reset_meta = client.post(
                    "/api/v1/showcase/reset",
                    headers={"X-PvM-Showcase": "reset"},
                ).raise_for_status().json()
                event_id = reset_meta["eventId"]
                noir = next(p for p in reset_meta["personas"] if p["rsn"] == "Noir")
                goblin = next(p for p in reset_meta["personas"] if p["rsn"] == "LootGoblin99")
                headers = {
                    "Authorization": "Bearer " + noir["token"],
                    "X-PvM-Event": event_id,
                }
                packs = client.get("/api/v1/packs", headers=headers).raise_for_status().json()
                self.assertEqual(len(packs), 3)
                self.assertTrue(any(p.get("spotlight") and p.get("count") == 4 for p in packs))

                queue = client.get("/api/v1/claims?view=queue", headers=headers).raise_for_status().json()
                self.assertEqual(queue["waiting"], 2)

                lg = client.get("/api/v1/league", headers=headers).raise_for_status().json()
                self.assertEqual(lg["round"], 2)
                self.assertEqual(len(lg["history"]), 1)
                self.assertTrue(any(o["status"] == "open" and o["dst"] == "Nightfall" for o in lg["offers"]))

                # Verify Sealed Amascut Joker art stays hidden before release, while Dragon Zuk is installed
                cat = client.get("/data/base-set.json").raise_for_status().json()
                self.assertTrue(cat["designs"]["base-209"].get("installed"))
                self.assertFalse(cat["designs"]["base-278"].get("installed"))

                # Verify live ban of LootGoblin99 unwinds their tainted trade cleanly
                roster = client.get("/api/v1/competition/roster", headers=headers).raise_for_status().json()
                goblin_id = next(p["id"] for p in roster["players"] if p["name"] == goblin["rsn"])
                ban_plan = client.get(f"/api/v1/competition/bans/{goblin_id}", headers=headers).raise_for_status().json()
                self.assertEqual(len(ban_plan["impact"]["trades"]), 1)
                client.post(f"/api/v1/competition/bans/{goblin_id}", headers=headers,
                            json={"reason": "RWT goblin caught on stream", "preview": ban_plan}).raise_for_status()
                verify(db_path)


if __name__ == "__main__":
    unittest.main()
