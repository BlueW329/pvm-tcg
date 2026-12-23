# Collector experience and league presentation

**Design follow-up · 2026-12-23 · Studio v0.1 & Stage 6 implementation**

Companion to [card finish variations](foil-variations.md) and [the league design](league-design.md).

## 1. Keep the game approachable

The ordinary player loop is deliberately short: **kill a boss → submit a screenshot → rip a pack → optionally check the collection.** Nobody should need a player guide for this loop.

Poker is an optional competitive layer that gives collectible cards a purpose. Familiar five-card hands make it easier for captains to play without learning an entirely new card game. Binder completion remains the main competition score; poker provides smaller placement bonuses and strategic choices. Captains see the projected hand category, material band, score and availability before submitting. A suggested best hand is a useful optional aid.

### Updated hand rule (Stage 6)

- Retire the permanent hand-strength floor on newly created discovery events. Teams may play a weaker hand in a later round.
- Once a hand is settled, the physical competitive copies used in it become **exhausted for the rest of that event**, rather than simply cooling down. Drafting, replacing or withdrawing a hand before the round deadline does not exhaust cards.
- Exhausted copies remain visible as collectibles and retain their binder completion credit. They **cannot** be used in another scored hand, **cannot** be reforged, and **cannot** be traded. Personal copies are unaffected.
- Rounds close every 72 hours, with a shortened final round on day 14. New events use five cards with at most one released Joker. Bronze scores 1–10 from high card to royal flush, or 14 for five of a kind. Add four points per tier above Bronze based on the lowest ordinary card. Suggestions are optional and may miss a stronger hand.
- Earlier collector previews retain their band scoring. Earlier main events retain their original cooldown or exhaustion setting.

## 2. Bronze full-art chase variants

The standard collection retains **280 unique illustrations**. Avoid lazy recolours between materials. As additional cosmetic surprises, alternate Bronze full-art chase presentations apply to the four Aces, four Kings, four Queens, four Jacks and the Seven of Hearts (17 of the 52 Bronze faces).

- These are optional chase appearances, not separate gameplay identities, stronger cards or additional standard binder slots.
- Reuse the same permanent design identity, with a separate layout variant flag (`fullArt`) and a stable copy-level finish record (`pack_finishes` / `team_finishes`).
- Keep originals and editable masters in a private Google Drive art folder, organised by permanent card ID and revision. Git tracks catalogue, templates, renderer, metadata and the asset manifest. Installed designs store content-hashed face files in `<db>.assets/` outside SQLite blobs.
- Track these alongside foil finishes in the optional **Variations obtained: X / Y** collection counter without affecting play or standings.

## 3. Sealed Prismatic Joker reveal

The 20 Jokers are gameplay-identical wildcards with comedic illustrations depicting recognisable PvM failures. Final artwork, jokes and reveal identities remain private until the organiser releases Jokers for the event.

Before an organiser releases the Jokers, sealed Jokers present a mysterious blank matte-black card sleeve with a subtle Prismatic glint, no face, no name, no rank, and no identifying illustration. A dramatic pack-opening sequence builds toward an imminent reveal, then abruptly halts:

> *Something stirs beyond the veil. It does not yet deem you worthy of an audience.*

- Freeze the real `base-261..280` design at award time. Never reroll when the reveal is blocked, the page refreshes, the server restarts or the organiser releases it.
- A single event-scoped, authorised and audited organiser command (`POST /api/v1/events/{id}/release-jokers`) releases sealed Jokers. It is idempotent and issues no additional rewards.
- The three ordinary cards in a four-card spotlight pack reveal and play normally while the fourth Joker remains sealed.
- **Gameplay balance lock:** Sealed Jokers **cannot** be played in poker hands or traded prematurely before the organiser releases Jokers for that event.
- Concealment is enforced server-side across API responses and `/data/designs/...` asset endpoints, never by CSS alone.

### Joker artwork direction

The early proof-of-concept cards are spacing and composition mockups for Studio v0.1, not final production assets. Use a premium Prismatic frame to contrast with a ridiculous but instantly recognisable encounter mishap. Keep each illustration readable at thumbnail size, favour a strong visual joke over tiny speech bubbles, and use one concise flavour line for the punchline. Render identity and provenance dynamically, rather than baking sample collector names or timestamps into the image.

A distinctive exception to the usual slapstick is a player distracted by something charming instead of doing their assigned encounter mechanic. The final roster, artwork briefs and captions should live in the private art vault until the public reveal; this document deliberately contains no individual punchlines.

## 4. Spoiler-free team binder

The competitive pack credits the team automatically at approval, while the paired personal pack is the player's reveal experience.

- For each viewer in a collector event, omit their own team copies linked to unopened personal packs completely from `GET /api/v1/team/binder`, `recentPulls`, and the default League view. Once the personal pack opens, eligible corresponding team holdings appear normally.
- Filter by viewer and paired award identity on the server, not by card design. Other teammates' eligible copies of the same design remain visible.
- Distinguish spoiler-filtered view counts (`hiddenCount`) from actual team competition totals (`actualStandardDesigns` and Hiscores) without disclosing hidden identities.
- Captains have an explicit spoiler-warned toggle in League (`?spoilers=true`) to inspect and play available competitive cards; sealed Joker identities remain secret and unplayable there too until released.

## 5. Production order

Validate one boss family and a secret rare in Studio, including mobile crops and low-power reveals. Rehearse a full round with volunteers before a prize event. Verify variations, scoring, exhaustion and the organiser release using test artwork. Released artwork remains public across events. Replacing a shared design while another event is sealed hides the new revision until release.

## 6. Goblin's Treasure Emporium™

Open the parody from Packs or the sealed Joker spread. Closing the shop returns to the same spread and keeps the sleeve click count. All offers and merchant buttons run the same local joke. The dialog has no payment fields, links to providers, form submission, network calls or game rewards. Its countdown restarts every ten seconds. Low-power and reduced-motion modes skip the slam.

Organisers use **Release sealed Jokers** in the event or league controls and enter an audit reason. This permanently releases the event's Jokers for play. Refreshing the player page switches the shop to the union celebration. The free key is cosmetic. Demo mode has a reversible preview.
