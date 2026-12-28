"""Run python -m tests.showcase_check with Playwright and its Chromium browser."""
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend.showcase import showcase
from tools.build_showcase import build


def offline(browser):
    page = browser.new_page(offline=True, reduced_motion="reduce", viewport={"width": 360, "height": 780})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda req: errors.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(build().as_uri())
    expect(page.locator("#eventBar")).to_contain_text("ROUND 2")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    exercise(page)
    page.click("#close")
    page.select_option("#persona", "Noir")
    page.click("[data-nav=packs]")
    expect(page.locator("[data-open]")).to_have_count(3)
    page.locator("[data-open]").first.click()
    expect(page.locator(".blackSleeve")).to_be_visible()
    page.click("#close")
    page.reload()
    expect(page.locator("[data-open]")).to_have_count(2)
    page.select_option("#persona", "Mimi")
    page.click("#leagueOpen")
    page.locator("summary", has_text="Organiser controls").click()
    page.click("#releaseJokers")
    expect(page.locator("#detail")).to_contain_text("Prismatic Jokers · Released")
    page.click("#close")
    page.click("main [data-emporium]")
    expect(page.locator(".geParty")).to_be_visible()
    assert not errors, errors
    page.close()
    print("PASS offline file, sample approval, pack, reload, Joker reveal and Emporium")


def hosted(browser, url):
    page = browser.new_page(reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(url)
    exercise(page)
    assert not errors, errors
    page.close()
    print("PASS custom designs, Round 2 hand, four personas, screenshot approval and award")


def exercise(page):
    page.set_default_timeout(6000)
    page.wait_for_function("document.querySelector('.custom img')?.naturalWidth > 0")
    page.click("#leagueOpen")
    expect(page.locator("#detail")).to_contain_text("Round 2")
    expect(page.locator("#detail")).to_contain_text("Played hands · 2")
    page.click("#useSuggested")
    page.click("#playHand")
    expect(page.locator("#clearHand")).to_be_visible()
    page.click("#close")
    page.select_option("#persona", "Mimi")
    expect(page.locator("#profile")).to_contain_text("Mimi")
    page.click("[data-nav=drops]")
    page.click('[data-claims="queue"]')
    page.locator("[data-claim]", has_text="Ash").click()
    page.wait_for_function("document.querySelector('[data-zoom] img')?.naturalWidth > 0")
    page.click('[value="approve"]')
    expect(page.locator('[data-claims="queue"]')).to_contain_text("(1)")
    page.select_option("#persona", "Ash")
    expect(page.locator("#profile")).to_contain_text("Ash")
    page.click("[data-nav=packs]")
    expect(page.locator("[data-open]")).to_have_count(3)
    page.locator("article", has_text="Sword piece").locator("[data-open]").click()
    expect(page.locator(".spread")).to_be_visible()
    page.click("#close")
    page.select_option("#persona", "Ember")
    expect(page.locator("#profile")).to_contain_text("Ember")
    page.click("#leagueOpen")
    expect(page.locator("#detail")).to_contain_text("Dawn Guard")


if __name__ == "__main__":
    with sync_playwright() as pw, TemporaryDirectory() as tmp, socket.socket() as sock:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        offline(browser)
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        server = uvicorn.Server(uvicorn.Config(showcase(Path(tmp)), log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            hosted(browser, f"http://127.0.0.1:{sock.getsockname()[1]}")
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            browser.close()
