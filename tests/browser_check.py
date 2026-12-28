"""Run with python -m tests.browser_check from a checkout with Playwright and Chrome."""
import json
import secrets
import socket
import tempfile
from pathlib import Path
from threading import Thread

from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import uvicorn
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect

from backend.accounts import approve, verified_character
from backend.catalogue import install, map_item
from backend.collection import Collection
from backend.discord_login import Discord
from backend.standings import event_window
from backend.local import FIXTURE, make_app, record_drop, seed
from backend.moderation import set_role
from backend.competition import trade
from backend.test_identity import signin
from backend.tracker import Tracker


def discord_signin(page,url,remember=False,uid="9876543210",expected="Team Lead"):
    def consent(route):
        query = parse_qs(urlsplit(route.request.url).query)
        assert query["scope"] == ["identify"]
        assert query["redirect_uri"] == [url + "/api/v1/discord/callback"]
        callback = query["redirect_uri"][0] + "?code=stub&state=" + query["state"][0]
        route.fulfill(status=302, headers={"Location":callback}, body="")

    page.route("https://discord.com/oauth2/authorize**", consent)
    expect(page.locator("input[type=password]")).to_have_count(0)
    if remember:
        page.check("#rememberDiscord")
    with patch.object(Discord,"identity",return_value=uid):
        page.click("#discordStart")
        if expected:
            expect(page.locator("#profile")).to_contain_text(expected)
        else:
            page.wait_for_selector("#lostLogin")


def check(page, url):
    page.on("pageerror", lambda error: print("Page error", error))
    page.goto(url + "/tests/smoke.html")
    page.wait_for_function("!document.querySelector('#result').textContent.startsWith('Running')", timeout=60000)
    result = page.locator("#result").inner_text()
    assert result.startswith("PASS"), result
    print(result)
    page.set_viewport_size({"width":390, "height":844})
    page.goto(url)
    discord_signin(page,url)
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
    expect(page.locator("#awards")).to_contain_text("Reversed by Team Lead")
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


def check_spread(page, url, store, tmp):
    """Populate actual studio assets and time the participant path under CPU throttling."""
    page.goto(url + "/studio/index.html")
    cid = verified_character(store, "Team Lead")
    path = Path(tmp) / "benchmark.design.json"
    for number in range(1, 19):
        asset = page.evaluate("""async n=>{
            const api=window.PvMCard;
            api.setFrame('Bronze');
            document.getElementById('lookupNumber').value=n;
            const d=await api.lookupDesign();
            api.set({title:d.title,rank:d.rank,suit:d.suit,number:n+'/260'});
            return api.exportDesign(d);
        }""", number)
        path.write_text(json.dumps(asset), encoding="utf-8")
        install(store, path)
        item = str(50000 + number)
        map_item(store, item, number, "Bronze")
        drop = dict(FIXTURE["drop"], characterId=cid, sourceId="spread-"+item, itemId=item)
        pack = record_drop(store, drop)
        store.open_pack(pack["playerId"], pack["id"])

    duplicate = record_drop(store,dict(drop,itemId="50001",sourceId="inspect-duplicate"))
    second = store.open_pack(duplicate["playerId"],duplicate["id"])["copies"][0]
    copies = [c for c in store.binder(duplicate["playerId"])["copies"] if c["designId"]=="base-001"]
    first = copies[0]
    requests = []
    page.on("request", lambda r: requests.append(r.url) if "/data/designs/" in r.url else None)
    session = page.context.new_cdp_session(page)
    session.send("Emulation.setCPUThrottlingRate", {"rate":4})
    page.set_viewport_size({"width":1366,"height":920})
    page.goto(url)
    page.add_init_script("performance.mark('login-start')")
    discord_signin(page,url)
    expect(page.locator("#book .custom img")).to_have_count(18)
    expect(page.locator("#book .pvm-stamp")).to_have_count(18)
    elapsed = page.evaluate("""async ()=>{
        const images=[...document.querySelectorAll('#book .custom img')];
        await Promise.all(images.map(i=>i.decode()));
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        return Math.round(performance.measure('spread','login-start').duration);
    }""")
    # Installed faces use content-hashed, immutable ?v= URLs.
    paths = [r.split("?")[0] for r in requests]
    assert len(set(paths)) == 18 and all(p.endswith("/thumb") for p in paths)
    assert all("?v=" in r for r in requests)
    assert page.evaluate("document.querySelector('#book').getAnimations({subtree:true}).length") == 0
    print(f"PASS desktop 18 distinct Studio thumbnails, login to decoded spread {elapsed} ms at 4x CPU slowdown")
    page.click("#lite")
    page.set_viewport_size({"width":390,"height":844})
    expect(page.locator("#book .custom img")).to_have_count(9)
    samples = page.evaluate("""async ()=>{
        const times=[];
        for(let i=0;i<8;i++){
            const start=performance.now();
            document.querySelector('[data-turn="'+(i%2?-1:1)+'"]').click();
            const images=[...document.querySelectorAll('#book .custom img')];
            if(images.length!==9||!images[0].src.split('?')[0].endsWith((i%2?'base-001':'base-010')+'/thumb'))
              throw Error('Wrong page');
            if(document.querySelector('#book').getAnimations({subtree:true}).length)
              throw Error('Animated in low power');
            await Promise.all(images.map(img=>img.decode()));
            await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
            times.push(Math.round(performance.now()-start));
        }
        return times;
    }""")
    assert all(r.split("?")[0].endswith("/thumb") for r in requests)
    page.locator("#book .slot").first.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#flip .custom img")).to_have_count(2)
    page.click("#flip")
    expect(page.locator("#flip")).to_have_attribute("aria-pressed","true")
    page.click("#copyInspector summary")
    record=page.locator("#copyResult")
    expect(record).to_contain_text("Binder mapping verified")
    expect(record).to_contain_text(first["id"])
    page.locator(".history [data-copy]").last.click()
    expect(record).to_contain_text(second["id"])
    expect(record).to_contain_text(second["packId"])
    expect(record).not_to_contain_text(first["id"])
    page.click("#close")
    page.click("#profile")
    page.click("#inspectorOpen")
    page.fill("#lookupCopy input",first["id"])
    page.click("#lookupCopy button")
    expect(record).to_contain_text(first["id"])
    expect(record).to_contain_text("Bronze · Slot 1")
    page.click("#close")
    page.click('[data-nav="team"]')
    page.locator('#book [data-card="base-001"]').click()
    page.click("#copyInspector summary")
    expect(record).to_contain_text(first["id"])
    print("PASS inspector duplicate switching, UID search and team binder")
    print(f"PASS mobile 9 cards, keyboard, flip, 4x CPU low-power turn times in ms {samples}")


def check_discord_and_ban(page, url):
    page.goto(url)
    discord_signin(page,url,True)
    page.reload()
    expect(page.locator("#profile")).to_contain_text("Team Lead")
    page.click("#profile")
    page.click("#competitionAdmin")
    page.click("#teamsOpen")
    page.select_option("#movePlayer [name=player]",index=1)
    page.select_option("#movePlayer [name=destination]","new")
    page.fill("#movePlayer [name=newTeam]","North")
    page.fill("#movePlayer [name=reason]","Roster balance")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#movePlayer button")
    expect(page.locator("#reviewStatus")).to_contain_text("to North")
    page.click("#teamsBack")
    page.select_option("#target", index=1)
    page.fill("#impact [name=reason]", "Synthetic competition breach")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#impact button")
    expect(page.locator("#status")).to_contain_text("Test Hero disqualified")
    page.click('[data-nav="scores"]')
    expect(page.locator("tbody")).not_to_contain_text("Test Hero")
    page.click("#profile")
    page.click("#competitionAdmin")
    page.click("#auditOpen")
    undo = page.locator('#auditRows [data-kind=undo]')
    expect(undo).to_contain_text("Synthetic competition breach")
    undo.locator("summary").first.click()
    expect(undo.locator(".credits")).to_have_text("Team Lead +1 token")
    undo.locator("[data-trace]").first.click()
    expect(page.locator("#auditRows > details")).to_have_count(2)
    expect(page.locator("#auditRows")).not_to_contain_text("Incorrect assignment")
    page.fill("#auditSearch [name=q]", "test hero")
    page.select_option("#auditSearch select", "ban")
    page.click("#auditSearch button")
    expect(page.locator("#auditRows > details")).to_have_count(1)
    expect(page.locator("#auditRows")).to_contain_text("Competition ban")
    page.select_option("#auditSearch select","move")
    page.click("#auditSearch button")
    expect(page.locator("#auditRows")).to_contain_text("→ North")
    page.click("#close")
    page.click("#eventsOpen")
    page.click("#createEvent")
    page.fill("#newEvent [name=title]","Winter test")
    page.fill("#newEvent [name=closes]","2090-01-01T10:00")
    page.fill("#newEvent [name=start]","2090-01-01T11:00")
    page.fill("#newEvent [name=end]","2090-01-04T11:00")
    expect(page.locator("#newEvent [name=inventory]")).to_have_value("dual")
    expect(page.locator("#newEvent [name=tokenCap]")).to_have_value("12")
    page.fill("#newEvent textarea","Which role?")
    page.click("#newEvent button")
    page.click("[data-register]")
    page.fill("#signUp [name=q1]","Tank")
    page.click("#signUp button")
    expect(page.locator("#reviewStatus")).to_contain_text("Registration saved")
    with page.expect_download() as downloaded:
        page.click("[data-export]")
    file=json.loads(downloaded.value.path().read_text())
    assert file["registrations"][0]["answers"]=={"q1":"Tank"}
    page.click("[data-manage]")
    page.click("#teamsOpen")
    expect(page.locator("#movePlayer [name=player]")).to_contain_text("Team Lead · Unassigned")
    page.select_option("#movePlayer [name=player]",index=1)
    expect(page.locator("#signupAnswers")).to_contain_text("Tank")
    expect(page.locator("#leagueOpen")).to_have_count(1)
    page.click("#close")
    print("PASS create event, registration, private JSON download and roster")
    replacement=page.context.browser.new_page()
    replacement.goto(url)
    discord_signin(replacement,url,uid="9876543212",expected=None)
    replacement.fill("[name=name]","Test Hero")
    replacement.click("#lostLogin")
    expect(replacement.locator("#code")).to_contain_text("privately in RuneScape")
    code=replacement.locator("#code").inner_text().split()[1]
    page.click("#profile")
    page.click("#recoverOpen")
    page.fill("#recover [name=name]","Test Hero")
    page.fill("#recover [name=code]",code)
    page.fill("#recover [name=reason]","In-game verification")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#recover button")
    expect(page.locator("#reviewStatus")).to_contain_text("Login replaced")
    page.click("#close")
    replacement.reload()
    discord_signin(replacement,url,uid="9876543212",expected="Test Hero")
    replacement.close()
    print("PASS recovery from an unused Discord login, admin confirmation and return")
    page.click("#profile")
    page.click("#exit")
    page.wait_for_selector("#discordStart")
    page.reload()
    page.wait_for_selector("#discordStart")
    print("PASS remembered Discord reload, logout, team move and audit")
    print("PASS audit copy trace, player search and credits")
    print("PASS simulated Discord sign-in, admin preview and competition ban")


def check_pilot(browser,tmp):
    # Synthetic loopback transport for Chrome. test_pilot covers HTTPS and the host gate.
    store=Collection(Path(tmp)/"pilot.sqlite")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        url="http://127.0.0.1:"+str(sock.getsockname()[1])
        discord=Discord("123",secrets.token_hex(16),url+"/api/v1/discord/callback")
        app=make_app(store,{},discord=discord,pilot_ids={"111","222"},public_host="127.0.0.1")
        with TestClient(app,base_url=url+"/api/v1/") as client:
            for uid,name in [(111,"Organizer"),(222,"Tester")]:
                headers=signin(client,uid)
                username=client.get("me",headers=headers).json()["username"]
                code=client.post("character",json={"name":name},headers=headers).json()["code"]
                approve(store,username,name,code,None)
            set_role(store,"Organizer","admin")
            admin=signin(client,111)
            planned=dict(name="Winter League",start="2090-01-02T00:00:00Z",
                         end="2090-01-03T00:00:00Z",closes="2090-01-01T12:00:00Z",questions=["Role?"])
            event=client.post("events",headers=admin,json=planned).json()
        sock.listen()
        server=uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
        thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        errors=[]
        def visit(uid,name,width):
            page=browser.new_page(viewport={"width":width,"height":812},reduced_motion="reduce")
            page.set_default_timeout(8000)
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(url)
            during_load=[]
            def pending_claim_status(route):
                # The event header exists before the final startup request returns.
                during_load.append(page.locator("#registerOpen").is_disabled())
                route.continue_()
            page.route("**/api/v1/pilot/packs",pending_claim_status,times=1)
            discord_signin(page,url,remember=True,uid=uid,expected=name)
            expect(page.locator("#eventsOpen")).to_be_enabled()
            assert during_load==[True]
            expect(page.locator("#registerOpen")).to_be_enabled()
            return page
        def fits(page):
            assert page.evaluate("""() => [document.documentElement,...document.querySelectorAll('dialog[open]')]
              .every(el=>el.scrollWidth<=el.clientWidth+1)"""),page.viewport_size
        try:
            player=visit("222","Tester",360)
            fits(player)
            player.click("#registerOpen")
            player.fill("#signUp input","Tank")
            player.click("#signUp button")
            expect(player.locator("#reviewStatus")).to_contain_text("Registration saved")
            fits(player)
            player.click("#close")
            player.click('[data-nav="team"]')
            expect(player.locator("main")).to_contain_text("Waiting for team assignment")
            player.click("#profile")
            expect(player.locator("#competitionAdmin")).to_have_count(0)
            player.click("#close")
            lead=visit("111","Organizer",1280)
            lead.click("#eventsOpen")
            lead.click("[data-manage]")
            lead.click("#teamsOpen")
            lead.select_option("#movePlayer [name=player]",index=1)
            lead.select_option("#movePlayer [name=destination]","new")
            lead.fill("#movePlayer [name=newTeam]","North")
            lead.fill("#movePlayer [name=reason]","Pilot")
            lead.once("dialog",lambda d:d.accept())
            lead.click("#movePlayer button")
            expect(lead.locator("#reviewStatus")).to_contain_text("to North")
            lead.click("#teamsBack")
            with patch("backend.events.now",return_value=event["start"]),patch("backend.pack_tester.clock",return_value=event["start"]):
                player.click("#refresh")
                expect(player.locator("#eventBar")).to_contain_text("North")
                player.click('[data-nav="packs"]')
                fits(player)
                with player.expect_response(lambda r:r.url.endswith("/pilot/packs") and r.request.method=="POST") as claim_response:
                    player.click("#claimPilot")
                assert claim_response.value.ok,claim_response.value.status
                expect(player.locator("[data-open]")).to_have_count(10)
                expect(player.locator("#claimPilot")).to_have_count(0)
                player.locator("[data-open]").first.click()
                player.click("#find")
                expect(player.locator("#book .card")).to_have_count(1)
                player.click('[data-period="event"]')
                expect(player.locator('[data-period="event"]')).to_have_attribute("aria-pressed","true")
                expect(player.locator("#book .card")).to_have_count(1)
                for width in (320,390,768,1280):
                    player.set_viewport_size({"width":width,"height":812})
                    fits(player)
                player.click('[data-nav="team"]')
                expect(player.locator("#book .card")).to_have_count(1)
                lead.click("#reviewEvent")
                award=lead.locator("#awards details").filter(has_text="Opened").first
                award.locator("summary").click()
                award.locator("input").fill("Rehearsal correction")
                lead.once("dialog",lambda d:d.accept())
                award.locator("button").click()
                expect(lead.locator("#awards")).to_contain_text("Rehearsal correction")
                player.click("#refresh")
                expect(player.locator("#book .card")).to_have_count(0)
                player.set_viewport_size({"width":360,"height":812})
                player.click("#dropsOpen")
                player.click("#submitDrop")
                player.select_option('#dropForm [name=encounter]',"tzkal-zuk")
                player.fill('#dropForm [name=item]',"Sword fragment")
                # Use the same image through both input paths. Remove the duplicate
                # before sending because one claim cannot attach the same file twice.
                player.evaluate("""async () => {
                  const c=document.createElement("canvas");
                  const image=await new Promise(r=>c.toBlob(r));
                  for(const type of ["paste","drop"]){
                    const data=new DataTransfer();
                    data.items.add(new File([image],"test.png",{type:"image/png"}));
                    if(type==="paste")document.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data}));
                    else document.querySelector("#dropZone").dispatchEvent(new DragEvent("drop",{dataTransfer:data}));
                  }
                }""")
                expect(player.locator("[data-remove]")).to_have_count(2)
                player.locator("[data-remove]").last.click()
                fits(player)
                player.click('#dropForm [type=submit]')
                expect(player.locator("#reviewStatus")).to_contain_text("Sent for review")
                player.click("#close")
                lead.click("#close")
                lead.click("#dropsOpen")
                lead.click('[data-claims="queue"]')
                lead.click("[data-claim]")
                lead.wait_for_function("document.querySelector('#proofs img')?.naturalWidth>0")
                lead.once("dialog",lambda d:d.accept())
                lead.click('#judge [value=approve]')
                expect(lead.locator(".drops")).to_contain_text("No submissions")
                player.click("#refresh")
                expect(player.locator('[data-nav="packs"] b')).to_have_text("10")
                lead.click("#verifiers")
                expect(lead.locator(".drops")).to_contain_text("approved")
                expect(lead.locator("#cleanup")).to_have_count(0)
                lead.select_option("#reviewer",label="Tester · Participant · 0 active")
                lead.once("dialog",lambda d:d.accept("Staffing"))
                lead.click("#reviewerActions button")
                expect(lead.locator("#reviewStatus")).to_contain_text("Verifier access updated")
                player.click("#dropsOpen")
                expect(player.locator('[data-claims="queue"]')).to_have_count(1)
                player.click("#close")
                lead.click("#close")
                player.click('[data-nav="drops"]')
                expect(player.locator("#dropsWorkspace")).to_contain_text("Sword fragment")
                player.click("#refresh")
                expect(player.locator("#refresh")).to_be_enabled()
                expect(player.locator("#dropsWorkspace")).to_contain_text("Sword fragment")
                expect(player.locator("#dropsWorkspace")).not_to_contain_text("Loading event drops")
                player.click('#dropsWorkspace [data-claims="queue"]')
                expect(player.locator('#dropsWorkspace [data-claims="queue"]')).to_have_attribute("aria-pressed","true")
                player.click("#refresh")
                expect(player.locator("#refresh")).to_be_enabled()
                expect(player.locator('#dropsWorkspace [data-claims="queue"]')).to_have_attribute("aria-pressed","true")
                fits(player)
                # Start a real queue reload and leave during the same JS turn,
                # before its response can resolve. A stale result must stay offscreen.
                player.evaluate("""async () => {
                    const {dropsMain} = await import('/participant/navigation.js');
                    const pending = dropsMain();
                    document.querySelector('[data-nav="packs"]').click();
                    await pending;
                }""")
                expect(player.locator('dialog[open]')).to_have_count(0)
                expect(player.locator(".packOrigin")).to_contain_text("TzKal-Zuk · Sword fragment")
                player.locator("[data-open]").first.click()
                expect(player.locator("#openNext")).to_contain_text("Open next pack (9)")
                player.click("#openNext")
                expect(player.locator("#openNext")).to_contain_text("Open next pack (8)")
                player.click("#find")
                player.click('[data-nav="team"]')
                expect(player.locator("#deck")).to_have_value("All")
                expect(player.locator("#book .missingBoss").first).to_be_visible()
                expect(player.locator("#book .tierPips").first).to_be_visible()
                fits(player)
                player.click('[data-nav="scores"]')
                expect(player.locator(".presenceBar")).to_contain_text("Tester")
                lead.click('[data-nav="scores"]')
                expect(lead.locator(".presenceBar")).to_contain_text("Organizer")
                expect(lead.locator(".presenceBar")).to_contain_text("Tester")
                expect(lead.locator(".pullsFeed")).to_contain_text("Tester")
                lead.click('[data-nav="team"]')
                lead.click("#profile")
                lead.click("#competitionAdmin")
                lead.click("#teamsOpen")
                expect(lead.locator("#movePlayer")).to_be_visible()
                lead.go_back()
                expect(lead.locator("dialog[open]")).to_have_count(0)
                expect(lead.locator(".presenceBar")).to_contain_text("Organizer")
                lead.click('[data-group="teams"]')
                expect(lead.locator('[data-group="teams"]')).to_have_attribute("aria-pressed","true")
                fits(player)
                fits(lead)
                print("PASS Bingo binder, full-page drops refresh, back-button listeners, chained pack open and 10m hiscores presence")
                print("PASS mobile paste, drag and drop, private review, approval, award and verifier grant")
            # Move the server clock across the retention boundary without changing
            # sessions. The claimant should lose the file but keep the approval.
            with patch("backend.events.now",return_value=event["end"]):
                lead.click("#dropsOpen")
                lead.click("#verifiers")
                lead.click("#cleanup")
                expect(lead.locator("#confirmBatch button")).to_be_disabled()
                lead.fill('#confirmBatch [name=reason]',"Event complete")
                lead.fill('#confirmBatch [name=confirmation]',"DELETE 1")
                lead.once("dialog",lambda d:d.accept())
                lead.click("#confirmBatch button")
                expect(lead.locator("#reviewStatus")).to_contain_text("Evidence deleted")
                player.click("#dropsOpen")
                player.click("[data-claim]")
                expect(player.locator("#proofs")).to_contain_text("Image deleted")
                expect(player.locator(".drops")).to_contain_text("Approved")
                print("PASS end-of-event warnings, typed batch deletion and preserved award")
            with TestClient(app,base_url=url+"/api/v1/") as setup:
                paired = setup.post("events", headers=admin, json=dict(
                    name="Paired", dual=True, closes=event["end"], start=event["end"],
                    end="2090-01-04T00:00:00Z")).raise_for_status().json()
                for index,auth in enumerate((admin,headers)):
                    scoped = dict(auth, **{"X-PvM-Event":paired["id"]})
                    pid = setup.get("me",headers=scoped).raise_for_status().json()["playerId"]
                    setup.post("events/"+paired["id"]+"/register",headers=scoped,
                               json={"answers":{}}).raise_for_status()
                    setup.post("competition/moves/"+pid,headers=dict(admin,**{"X-PvM-Event":paired["id"]}),
                               json=dict(fromTeam=None,toTeam="West",version=0,create=index==0,
                                         reason="Rehearsal",start=paired["start"],end=paired["end"])).raise_for_status()
            with patch("backend.events.now",return_value=paired["start"]):
                drop = dict(FIXTURE["drop"],characterId=verified_character(store,"Tester"),
                            sourceId="paired",occurredAt=paired["start"],receivedAt=paired["start"])
                with patch("backend.discovery.reward",return_value=(["base-001"]*3, ["native"]*3)):
                    store.accept(drop,evidence="fixture",rule="standard-v1",encounter_id="general-graardor")
                for page, is_owner in ((lead, False), (player, True)):
                    page.reload()
                    expect(page.locator("#eventBar")).to_contain_text("Spotlight")
                    page.click('[data-nav="team"]')
                    expect(page.locator(".scopeHint")).to_contain_text("West · Paired · Credited on approval")
                    if is_owner:
                        expect(page.locator(".progress")).to_contain_text("0 / 260")
                        expect(page.locator(".scopeHint")).to_contain_text("3 of your unopened team cards hidden (Team total: 1 / 260)")
                    else:
                        expect(page.locator(".progress")).to_contain_text("1 / 260")
                    fits(page)
                    page.click('[data-nav="personal"]')
                    page.click('[data-period="event"]')
                    expect(page.locator(".progress")).to_contain_text("0 / 260")
                    page.click('[data-nav="packs"]')
                    expect(page.locator("#claimPilot")).to_have_count(0)
                lead.click("#leagueOpen")
                lead.locator("summary",has_text="Organiser controls").click()
                lead.select_option("#boardMode","positions")
                lead.once("dialog",lambda d:d.accept())
                lead.click("#applyBoard")
                expect(lead.locator(".competitionBoard")).to_contain_text("Positions only")
                lead.locator("summary",has_text="Captain assignments").click()
                lead.locator("p",has_text="Tester").locator("button[data-role]").click()
                expect(lead.locator("p",has_text="Tester").locator("button[data-role]")).to_have_text("Revoke")
                player.click("#leagueOpen")
                expect(player.locator("#toggleSpoilers")).to_be_visible()
                player.once("dialog",lambda d:d.accept())
                player.click("#toggleSpoilers")
                expect(player.locator(".spoilerBox")).to_contain_text("Spoiler view active")
                player.click("#teamForge")
                for _ in range(3):
                    player.locator("[data-add]").first.click()
                player.once("dialog",lambda d:d.accept())
                player.click("#commitForge")
                expect(player.locator("#detail")).to_contain_text("Added to the team binder")
                player.click("#inspectForge")
                expect(player.locator("#reward")).to_contain_text("1 owned")
                expect(player.locator(".variationsCount")).to_contain_text("Variations obtained: 1 /")
                print("PASS captain spoiler toggle, team reforge, variation counter and inspection")
                with TestClient(app,base_url=url+"/api/v1/") as setup:
                    scoped = dict(admin, **{"X-PvM-Event":paired["id"]})
                    pid = setup.get("me",headers=scoped).raise_for_status().json()["playerId"]
                    setup.post("competition/moves/"+pid,headers=scoped,json=dict(
                        fromTeam="West",toTeam="East",version=1,create=True,reason="Second captain",
                        start=paired["start"],end=paired["end"])).raise_for_status()
                    setup.post("league",headers=scoped,json=dict(action="role",player=pid,grant=True)).raise_for_status()
                with patch("backend.discovery.reward",return_value=(["base-002"]*3, ["native"]*3)):
                    store.accept(dict(drop,characterId=verified_character(store,"Organizer"),sourceId="payment"),
                                 evidence="fixture",rule="standard-v1",encounter_id="general-graardor")
                lead.click("#reloadLeague")
                lead.once("dialog",lambda d:d.accept())
                lead.click("#toggleSpoilers")
                expect(lead.locator(".spoilerBox")).to_contain_text("Spoiler view active")
                player.click("#close")
                player.click("#leagueOpen")
                player.select_option("#want","base-002")
                player.once("dialog",lambda d:d.accept())
                player.click("#sendOffer")
                expect(player.locator("#detail")).to_contain_text("3 tokens available")
                expect(player.locator('[data-answer="cancel"]')).to_be_visible()
                lead.click("#reloadLeague")
                lead.once("dialog",lambda d:d.accept())
                expect(lead.locator('#give option')).to_have_count(1)
                expect(lead.locator('#pool button')).to_have_count(1)
                expect(lead.locator('#pool')).to_contain_text("3 ready")
                expect(lead.locator('select[aria-label="Return copy"] option')).to_have_count(1)
                lead.click('[data-answer="accept"]')
                expect(lead.locator("#detail")).to_contain_text("accepted")
                expect(lead.locator("#pool")).to_contain_text("Reforged")
                player.click("#reloadLeague")
                expect(player.locator("#detail")).to_contain_text("accepted")
                expect(player.locator("#pool")).not_to_contain_text("Reforged")
                draw = ["base-001","base-003","base-004","base-261"]
                with patch("backend.discovery.reward",return_value=(draw, ["native"]*3+["joker"])):
                    store.accept(dict(drop,sourceId="wild"), evidence="fixture",rule="standard-v1",
                                 encounter_id="amascut")
                player.click("#close")
                player.click('[data-nav="packs"]')
                # Refresh after the second award. Earlier pilot packs remain in the inbox.
                player.click("#refresh")
                expect(player.locator('[data-open]')).to_have_count(10)
                opens=[]
                player.on("request",lambda req: opens.append(req.url) if req.url.endswith("/open") else None)
                player.locator('[data-open]').nth(-2).click()
                expect(player.locator('.spread .card')).to_have_count(3)
                expect(player.locator('#skipDeal')).to_have_count(0)
                player.click('[data-reward="1"]')
                index=player.locator('.history [data-copy]').count()-2
                expect(player.locator('.history [aria-pressed=true]')).to_have_attribute("data-copy",str(index))
                player.click('#backToPack')
                fits(player)
                player.click('#close')
                player.emulate_media(reduced_motion="no-preference")
                player.locator('[data-open]').last.click()
                expect(player.locator('.dealing .pullBack')).to_have_count(4)
                expect(player.locator('.veiled .pillar')).to_have_count(1)
                player.click('#skipDeal')
                expect(player.locator('.veilLight')).to_have_count(0)
                expect(player.locator('.promoted .blackSleeve')).to_be_visible()
                expect(player.locator('.promoted .card')).to_have_count(0)
                expect(player.locator('.spread .card')).to_have_count(3)
                fits(player)
                player.click('#replayDeal')
                expect(player.locator('#skipDeal')).to_be_visible()
                expect(player.locator('#openNext')).to_be_visible(timeout=7500)
                expect(player.locator('.spreadResult')).to_contain_text("beyond the veil")
                sleeve=player.get_by_role("button",name="Knock on the sealed card")
                dialogue=player.locator(".spreadResult")
                sleeve.press("Enter")
                expect(dialogue).to_have_text("Something stirs beyond the veil.")
                def knock(n):
                    sleeve.evaluate("(el,n)=>{for(let i=0;i<n;i++) el.click()}",n)
                knock(48)
                expect(dialogue).to_have_text("One more.")
                sleeve.click()
                expect(sleeve.locator(".pillar")).to_have_count(1)
                knock(19)
                expect(sleeve.locator(".sleevePitch")).to_have_text("BUY KEYS")
                expect(dialogue).to_have_text("Nice.")
                knock(931)
                expect(dialogue).to_contain_text("A Sense of Pride")
                expect(sleeve.locator(".blackSleeve")).to_be_visible()
                fits(player)
                # The shop lives over the spread and never navigates or takes input.
                player.click('.spread [data-emporium]')
                shop=player.locator('#emporium')
                expect(shop.locator('.geProduct')).to_have_count(5)
                expect(shop.locator('.geAdmin')).to_have_count(0)
                expect(shop.locator('form,input,textarea,select,[contenteditable],iframe,a')).to_have_count(0)
                fits(player)
                shop.locator('.geProduct button').first.click()
                expect(shop.locator('.geImpact')).to_be_visible()
                player.keyboard.press('Escape')
                expect(shop).to_have_count(0)
                expect(dialogue).to_contain_text("A Sense of Pride")
                assert len(opens)==2,opens
                player.click('#close')
                print("PASS paired spread, duplicate inspection, spotlight sleeve, skip and local replay")
                lead.locator("summary",has_text="Organiser controls").click()
                lead.once("dialog",lambda d:d.accept("Grand Joker reveal"))
                lead.click("#releaseJokers")
                expect(lead.locator("#detail")).to_contain_text("Prismatic Jokers · Released")
                player.click("#refresh")
                expect(player.locator('main [data-emporium]')).to_contain_text("Union victory")
                player.click('main [data-emporium]')
                expect(shop.locator('.geParty')).to_be_visible()
                expect(shop.locator('.geMethods')).to_have_count(0)
                shop.locator('.geParty button').click()
                expect(shop.locator('.geImpact h3')).to_contain_text('Management has caved')
                fits(player)
                player.click('.geClose')
                print("PASS cosmetic shop, instant exit and audited Joker release")
                player.click("#leagueOpen")
                expect(player.locator("#pool button")).to_have_count(5)
                for _ in range(5):
                    player.locator("#pool button:enabled").first.click()
                expect(player.locator("#evaluation")).to_contain_text("Five of a kind · +14 pts")
                player.click("#playHand")
                expect(player.locator("#clearHand")).to_be_visible()
                with lead.expect_response(lambda r: r.request.method == "GET" and r.url.split("?")[0].endswith("/api/v1/league")) as refreshed:
                    lead.click("#reloadLeague")
                blind = refreshed.value.json()
                assert not blind["history"] and not blind["submissions"] and not blind["hand"]
                expect(lead.locator("#detail")).not_to_contain_text("Five of a kind · +14 pts")
            with patch("backend.events.now",return_value=paired["end"]):
                lead.click("#reloadLeague")
                lead.locator("summary",has_text="Played hands · 1").click()
                expect(lead.locator("#detail")).to_contain_text("Five of a kind · +14 pts")
                lead.locator("summary",has_text="Organiser controls").click()
                lead.click("#settleHands")
                expect(lead.locator("#settleHands")).not_to_be_visible()
                player.click("#close")
                player.click('[data-nav="scores"]')
                player.click('[data-group="teams"]')
                expect(player.locator(".competitionBoard")).to_contain_text("Positions only")
                expect(player.locator(".scoreRow:not(.mine) strong")).to_have_text("Hidden")
                print("PASS website visibility, blind submission, Joker scoring and public reveal")
            assert not errors,errors
            print("PASS private pilot signup, admin assignment, 320–1280px layout, reduced motion, claim, open, both binders, correction")
        finally:
            server.should_exit=True
            thread.join(timeout=5)


def check_practice(page, url):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda r: errors.append(r.url) if "/api/v1/" in r.url else None)
    page.on("dialog", lambda dialog: dialog.accept())
    page.emulate_media(reduced_motion="reduce")
    page.set_viewport_size({"width": 320, "height": 720})
    page.goto(url + "/participant/index.html")
    page.click('[data-period="event"]')
    expect(page.locator(".scopeHint")).to_contain_text("Winter Clan League")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.click('[data-nav="drops"]')
    page.click("#practiceClaim")
    expect(page.locator("#practiceClaim")).to_have_text("View packs")
    page.click("#practiceClaim")
    expect(page.locator("[data-open]")).to_have_count(4)
    page.locator("[data-open]").first.click()
    expect(page.locator(".blackSleeve")).to_be_visible()
    page.click('[data-reward="0"]')
    expect(page.locator("#finishBadge")).to_contain_text("Full Art")
    page.click("#backToPack")
    expect(page.locator(".blackSleeve")).to_be_visible()
    page.click("#close")
    page.reload()
    expect(page.locator("[data-open]")).to_have_count(3)
    page.click("#leagueOpen")
    page.click("#toggleSpoilers")
    expect(page.locator(".spoilerBox")).to_contain_text("Spoiler view active")
    page.locator("summary",has_text="Organiser controls").click()
    page.click("#releaseJokers")
    expect(page.locator("#detail")).to_contain_text("Prismatic Jokers · Released")
    page.click("#useSuggested")
    expect(page.locator("#evaluation")).to_contain_text("Five of a kind")
    page.click("#playHand")
    expect(page.locator("#clearHand")).to_be_visible()
    page.locator("summary",has_text="Organiser controls").click()
    page.click("#settleHands")
    expect(page.locator("#pool")).to_contain_text("exhausted")
    page.click("#close")
    page.click('main [data-emporium]')
    expect(page.locator(".geParty")).to_be_visible()
    page.click(".geClose")
    page.click("#profile")
    page.click("#exit")
    expect(page.locator("#practiceGuide")).to_be_enabled()
    page.click('[data-nav="packs"]')
    expect(page.locator("[data-open]")).to_have_count(3)
    expect(page.locator("main [data-emporium]")).to_contain_text("Parody shop")
    assert not errors, errors
    page.close()
    print("PASS isolated practice event, spotlight, league, union, reset and mobile layout")


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, sync_playwright() as pw:
        store = Collection(Path(tmp) / "browser.sqlite")
        seed(store)
        feed = Path(tmp) / "feed.json"
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        discord = Discord("123",secrets.token_hex(16),url + "/api/v1/discord/callback")
        event = event_window("Browser league","2026-12-01T00:00:00Z","2027-01-01T00:00:00Z")
        app = make_app(store, {}, event, tracker=Tracker(store, feed), test_packs=True, discord=discord)
        # Expose only the browser test resources in this throwaway app.
        app.mount("/tests", StaticFiles(directory="tests"))
        app.mount("/data", StaticFiles(directory="data"))
        with TestClient(app,base_url=url+"/api/v1/",client=("127.0.0.2",12345)) as client:
            for uid,name in [(9876543210,"Team Lead"),(9876543211,"Test Hero")]:
                headers=signin(client,uid)
                username=client.get("me",headers=headers).json()["username"]
                link=client.post("character",json=dict(name=name),headers=headers)
                approve(store,username,name,link.json()["code"],"test-team")
        set_role(store, "Team Lead", "admin")
        cid = verified_character(store, "Team Lead")
        record = dict(FIXTURE["drop"], characterId=cid, sourceId="browser-sync", seq=1)
        feed.write_text(json.dumps({cid: dict(through=2, records=[record])}))
        drop = dict(FIXTURE["drop"], characterId=verified_character(store, "Test Hero"))
        pack = record_drop(store, drop)
        store.open_pack(pack["playerId"], pack["id"])
        sock.listen()
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(channel="chrome")
            check_practice(browser.new_page(), url)
            check(browser.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]))
            check_spread(browser.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]), store, tmp)
            hero = pack["playerId"]
            fresh = record_drop(store, dict(drop, sourceId="audit-original"))
            original = store.open_pack(hero,fresh["id"])["copies"][0]["id"]
            lead = record_drop(store, dict(drop, characterId=cid, sourceId="audit-swap"))
            payment = store.open_pack(lead["playerId"],lead["id"])["copies"][0]["id"]
            trade(store,event,hero,original,lead["playerId"],payment)
            check_discord_and_ban(browser.new_page(), url)
            check_pilot(browser,tmp)
            browser.close()
            assert not store.binder(pack["playerId"])["copies"]
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
