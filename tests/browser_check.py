"""Run with python -m tests.browser_check from a checkout with Playwright and Chrome."""
import json
import secrets
import socket
import tempfile
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect

from backend.accounts import approve, verified_character
from backend.collection import Collection
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role
from backend.tracker import Tracker


def check(page, url, password):
    page.on("pageerror", lambda error: print("Page error", error))
    page.goto(url + "/tests/smoke.html")
    page.wait_for_function("!document.querySelector('#result').textContent.startsWith('Running')", timeout=60000)
    result = page.locator("#result").inner_text()
    assert result.startswith("PASS"), result
    print(result)
    page.set_viewport_size({"width":390, "height":844})
    page.goto(url)
    page.fill("[name=username]", "Reviewer")
    page.fill("[name=password]", password)
    page.click("form button.gold")
    page.click("#profile")
    page.click("#syncDrops")
    expect(page.locator("#syncReport")).to_contain_text("First missing record 2")
    expect(page.locator('[data-nav="packs"] b')).to_have_text("1")
    page.click("#syncDrops")
    expect(page.locator("#syncReport")).to_contain_text("0 new packs")
    expect(page.locator('[data-nav="packs"] b')).to_have_text("1")
    print("PASS fixture sync, gap reporting and deduplication")
    page.click("#reviewTeam")
    page.fill("#lookupAward input", FIXTURE["drop"]["sourceId"])
    page.click("#lookupAward button")
    expect(page.locator("#awards summary")).to_have_count(1)
    page.click("#awards summary")
    expect(page.locator("#awards")).to_contain_text("Test Hero")
    page.fill("#awards [name=reason]", "Incorrect assignment")
    page.on("dialog", lambda dialog: dialog.accept())
    page.click("#awards button")
    expect(page.locator("#awards summary")).to_contain_text("Reversed")
    page.click("#awards summary")
    expect(page.locator("#awards")).to_contain_text("Incorrect assignment")
    print("PASS mobile review and audit")
    page.click("#close")
    page.click('[data-nav="packs"]')
    page.click("#spawnPacks")
    expect(page.locator(".testTier")).to_have_count(10)
    expect(page.locator("[data-open]")).to_have_count(11)
    page.locator('article:has([data-tier="Prismatic"]) button').click()
    page.click("#reveal .skip")
    expect(page.locator("#origin")).to_contain_text("loot goblin")
    page.click("#find")
    expect(page.locator('[data-nav="packs"] b')).to_have_text("10")
    print("PASS persistent test packs, Prismatic reveal and source")


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, sync_playwright() as pw:
        store = Collection(Path(tmp) / "browser.sqlite")
        seed(store)
        feed = Path(tmp) / "feed.json"
        app = make_app(store, {}, tracker=Tracker(store, feed), test_packs=True)
        # Expose only the browser test resources in this throwaway app.
        app.mount("/tests", StaticFiles(directory="tests"))
        app.mount("/data", StaticFiles(directory="data"))
        password = secrets.token_hex(16)
        with TestClient(app, base_url="http://localhost/api/v1/") as client:
            for username, name in [("Reviewer", "Team Lead"), ("Collector", "Test Hero")]:
                token = client.post("register", json=dict(username=username,password=password)).json()["token"]
                link = client.post("character", json=dict(name=name), headers={"Authorization":"Bearer "+token})
                approve(store, username, name, link.json()["code"], "test-team")
        set_role(store, "Team Lead", "moderator")
        cid = verified_character(store, "Team Lead")
        record = dict(FIXTURE["drop"], characterId=cid, sourceId="browser-sync", seq=1)
        feed.write_text(json.dumps({cid: dict(through=2, records=[record])}))
        drop = dict(FIXTURE["drop"], characterId=verified_character(store, "Test Hero"))
        pack = record_drop(store, drop)
        store.open_pack(pack["playerId"], pack["id"])
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            check(browser.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]), password)
            browser.close()
            assert not store.binder(pack["playerId"])["copies"]
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
