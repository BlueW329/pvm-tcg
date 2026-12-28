# PvM TCG

## Try the clan showcase

**Offline** · Save the standalone HTML attachment and open it directly in a modern browser. Look for **Offline showcase · Round 2 / 5** above the binder. Use the persona selector to try all four roles below. Guide opens a walkthrough. Your progress stays in this browser when file storage is available. Profile → Reset preview resets all four roles.

The offline game uses a snapshot of a newly seeded showcase with built-in sample screenshots. Mimi can review the samples, change score visibility, release Jokers and end rounds manually. Captains can exchange cards with each other. Use the local server for new uploads, the real clock and full administration.

To regenerate the HTML from source, install the same Python 3.12 dependencies as the local server below and run `python tools/build_showcase.py`. Send only `dist/pvm-tcg-showcase.html` to players. All assets are embedded. Players need no Python or network connection.

**Local server** · For the shared Round 2 demo, extract the full project and run these commands from its root using Python 3.12 in a virtual environment.

```sh
python -m pip install -r backend/requirements.txt
python -m backend.showcase
```

Open [the showcase](http://127.0.0.1:8001/) and use the selector above the binder. Use `--port 8002` if 8001 is busy. All four personas share a temporary event with four illustrated designs, sample screenshots, two settled hands and live Round 2 play.

- **Noir** captains Nightfall. Open League and submit the suggested hand.
- **Ember** captains Dawn Guard. Check the opposing team's cards and standings.
- **Mimi** is the organiser. Open Drops → Review queue and approve Ash's sample.
- **Ash** can open the awarded pack and inspect its contents.

Keep the demo on loopback. Anyone with access can use the organiser role. Use sample data only. Ctrl+C stops the server and discards the temporary event. Restart for a fresh seed. The offline practice game and this session are independent.

For a browser check, install Playwright and its Chromium browser, then run `python -m tests.showcase_check`. The check builds the offline file, exercises it with networking disabled and starts an isolated server on a free port.

## Project guides

[Two-pack rehearsal guide](docs/league-awards.md) · [Clan league build order and decisions](docs/league-roadmap.md) · [Balance checklist](docs/league-balance.md)

[Experimental team league, reforging and simulator](docs/league.md) · Opt-in rehearsal only

[Screenshot submissions and review](docs/drop-review.md) · [Invite-only deployment](deploy/README.md) · [Readiness and remaining work](docs/pilot-readiness.md)

**0.1.0-alpha · Private prototype**

## MVP goal

Track RuneScape 3 drops, award personal packs and show the same earned cards in individual and team binders. Collection standings show progress. The current alpha supports editing and inspection with demonstration data. The [local server](backend/) persists synthetic drops, packs and card ownership. Live tracking is still planned.

Start with the [delivery plan](docs/roadmap.md) and [one-drop example](tests/fixtures/collection.json). The [participant site](participant/) uses the local collection API. The [league experiment](docs/league.md) is available separately for rehearsals.

## Participant website

Follow the [server setup](backend/README.md) and open [PvM TCG](http://127.0.0.1:8001/) for the account-backed site. Configure Discord and sign in and verify a simulated character using the operator command. For a quick tour without accounts, visit [the practice event](http://127.0.0.1:8001/participant/index.html). It saves simulated play in your browser and never calls the account API. Open **Guide** for a tour. The pilot keeps this demo route disabled.

1. Approve the sample in **Drops**. Open the first spotlight pack in **Packs** and tap the sealed sleeve. Inspect any ordinary card to see its finish.
2. In **League**, try a trade, reforge a set or submit a suggested hand. Organiser controls can end a practice round, publish scores and release Jokers. Return to the Emporium after release.
3. Switch between **All events** and **This event** in My binder. Previously opened single-card practice rewards stay in the older collection.

The demo uses scripted rewards and one simulated incoming offer. Outgoing offers can be cancelled or expire at round end. Use the account-backed site for registration, screenshot review, live trading, private reward settings and moderation.

Switch decks, drag horizontally, swipe, use arrow keys or tap the page buttons. Select a card to inspect it and tap again to flip. A narrow viewport shows one nine-pocket sheet. A wide viewport shows two. Low power and reduced motion skip the animated turn. Profile → Reset preview restores the practice packs.

The participant site uses a single generated placeholder illustration sheet for 12 fantasy motifs shared across the catalogue. It does not import editable card files. Install [neutral Studio designs](docs/studio.md#neutral-catalogue-designs) by permanent ID to replace placeholders. The views registry maps navigation entries to render functions.

## Try the original prototypes locally

Open [studio/index.html](studio/index.html) or [website/index.html](website/index.html) from a local checkout. Both run without a build step or external libraries. Keep the directory structure intact.

1. Paste artwork into the studio. Pick a frame and try Framed or Full art. Flip the card to paste a reverse.
2. Edit the card, adjust the foil and save an editable project. Use **Export web** to create a smaller display copy.
3. Drop the web JSON onto the binder. Click to flip, or select Inspect for a larger view. Low power disables foil animation.

For development, run these from the repository root with Node 18+ and Python 3 available.

```sh
node --test tests/*.test.cjs
python3 -m http.server 8000 --bind 127.0.0.1
```

Open [Studio](http://127.0.0.1:8000/studio/), [Binder](http://127.0.0.1:8000/website/) or the [browser smoke test](http://127.0.0.1:8000/tests/smoke.html). The browser demos still run independently of the server. Unsaved demo changes are lost on refresh.

## Where to work

| Path | Purpose |
| --- | --- |
| [studio](studio/) | Card editor, custom masks, field bindings and export |
| [participant](participant/) | Participant website, binders, packs and hiscores |
| [website](website/) | Collection demo and import controls |
| [renderer](renderer/) | Shared card drawing and lightweight binder |
| [assets](assets/) | Material palettes and reverse artwork guidance |
| [data](data/) | Draft roster, collector numbers and odds |
| [backend](backend/) | Local collection API, migrations and synthetic intake |
| [docs](docs/) | [Design](docs/design.md), [editor and integration guide](docs/studio.md), [roadmap](docs/roadmap.md) |
| [tests](tests/) | Catalogue, script and browser checks |

Reassess drop tracking after the January 2027 Drop Log update. No live integration is assumed.

## Attribution

Created using intellectual property belonging to Jagex Limited under the terms of Jagex's Fan Content Policy. This content is not endorsed by or affiliated with Jagex.

Keep original screenshots and private player data outside this repository. No project licence has been selected.
