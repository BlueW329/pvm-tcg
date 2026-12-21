# PvM TCG

**0.1.0-alpha · Private prototype**

## MVP goal

Track RuneScape 3 drops, award personal packs and show the same earned cards in individual and team binders. Collection standings show progress. The current alpha supports editing and inspection with demonstration data. The [local server](backend/) persists synthetic drops, packs and card ownership. Live tracking is still planned.

Start with the [delivery plan](docs/roadmap.md) and [one-drop example](tests/fixtures/collection.json). Next, connect the binder demo to the local collection API. Keep [poker, trading and competitive events](docs/team-events.md) for a later release.

## Try it locally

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
