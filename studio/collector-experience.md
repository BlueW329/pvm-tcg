# Collector experience and league presentation

**Design follow-up · 2026-12-23 · Studio v0.1 planning**

Companion to [card finish variations](foil-variations.md) and [the league design](../docs/league-design.md). This records product decisions and proposed presentation; it is not an implemented rules migration.

## 1. Keep the game approachable

The ordinary player loop is deliberately short: **kill a boss → submit a screenshot → rip a pack → optionally check the collection.** Nobody should need a player guide for this loop.

Poker is an optional competitive layer that gives collectible cards a purpose. Familiar five-card hands make it easier for captains to play without learning an entirely new card game. Binder completion remains the main competition score; poker provides smaller placement bonuses and strategic choices. Captains see the projected hand category, material band, score and availability before submitting. A suggested best hand is a useful optional aid.

### Updated hand rule

- Retire the permanent hand-strength floor. Teams may play a weaker hand in a later round.
- Once a hand is settled, the physical competitive copies used in it become **exhausted for the rest of that event**, rather than simply cooling down. Drafting, replacing or withdrawing a hand does not exhaust cards.
- Exhausted copies remain visible as collectibles and retain their binder completion credit. They cannot be used in another scored hand. Personal copies are unaffected.
- Exhausted team copies cannot be traded or reforged. See the [league rules](../docs/league-awards.md#scoring-and-visibility) for existing events.
- Keep the existing intended cadence (days 3, 6, 9, 12 and 14), lowest ordinary material band, standard poker categories, and at most one Joker (including five of a kind). Exact material bands, tie/partial-hand scoring and any special bonus remain tuning decisions.

Update the league roadmap/evaluator and tests when implementing; do not silently apply these rules to an existing event. Rehearse whether exhaustion makes later rounds feasible and how much incentive it gives teams to bank strong hands.

## 2. Bronze full-art chase variants

The standard collection retains **280 unique illustrations**. Avoid lazy recolours between materials. As additional cosmetic surprises, plan alternate Bronze full-art presentations for the four Aces, four Kings, four Queens, four Jacks and the Seven of Hearts (17 of the 52 Bronze faces).

- These are optional chase appearances, not separate gameplay identities, stronger cards or additional standard binder slots.
- Reuse the same permanent design identity, with a separate artwork/layout variant ID and a stable copy-level finish record. A full-art variant may use a distinct illustration; do not require one for every Bronze face.
- Produce in waves; validate a small sample in the Studio and mobile/desktop binder before completing all 17.
- Keep originals and editable masters in a private Google Drive art folder, organised by permanent card ID and revision. Git tracks catalogue, templates, renderer, metadata and the asset manifest. Publish only approved optimized assets.
- Track these alongside foil finishes in the optional **Variations obtained: X / Y** collection counter without affecting play or standings. Define a finite allowed variant list for each design.

## 3. Sealed Prismatic Joker reveal

The 20 Jokers are gameplay-identical wildcards but have different comedic illustrations depicting recognisable PvM failures. Treat them as collectible clan humour, not alternate gameplay powers. Keep final artwork, jokes and reveal identities private until launch/release.

Before an organiser releases the Jokers, present a mysterious blank matte-black card/sleeve with an extremely subtle Prismatic glint, no face, no name, no rank, and no identifying illustration. A spectacular pack-opening animation builds to an imminent reveal, then abruptly refuses to proceed. The solemn tone sets up the eventual ridiculous punchline.

Possible temporary flavour text (draft): *Something stirs beyond the veil. It does not yet deem you worthy of an audience.* An equally suitable tone is mock-serious commentary from the Elder Gods about reviewing a disastrous encounter.

- Freeze the result at award time. Never reroll when the reveal is blocked, the page refreshes, the server restarts or the organiser releases it.
- A single event-scoped, authorised and audited organiser command releases sealed Jokers. It must be safe to repeat and must not issue additional rewards.
- Prefer allowing the three ordinary cards in a pack to reveal normally while its Joker remains sealed, so an unusually good pull does not disadvantage a player. Confirm whether the sealed wildcard can already be used competitively or remains unavailable until release; never leak its cosmetic identity through that choice.
- Before release, do not serve unrevealed art, captions, design IDs or revealing asset paths to unauthorised clients. Concealment must be enforced by server responses and asset access, not CSS.
- Test refresh/restart, partially revealed packs, repeated release, paired credits, moderation and recovery. Honour low-power/reduced-motion settings.

### Joker artwork direction

The early proof-of-concept cards are spacing and composition mockups for Studio v0.1, not final production assets. Use a premium Prismatic frame to contrast with a ridiculous but instantly recognisable encounter mishap. Keep each illustration readable at thumbnail size, favour a strong visual joke over tiny speech bubbles, and use one concise flavour line for the punchline. Render identity and provenance dynamically, rather than baking sample collector names or timestamps into the image.

A distinctive exception to the usual slapstick is a player distracted by something charming instead of doing their assigned encounter mechanic. The final roster, artwork briefs and captions should live in the private art vault until the public reveal; this document deliberately contains no individual punchlines.

## 4. Spoiler-free team binder

The competitive pack credits the team automatically at approval, while the paired personal pack is the player's reveal experience. Do not spoil that experience in the team binder.

- For each viewer, omit their own team copies linked to unopened personal packs completely. Do not display a card back, greyed card, empty-box indicator tied to it, or identifying placeholder. Once the personal pack opens, show eligible corresponding team holdings normally.
- Filter by viewer and paired award/copy identity on the server, not just by card design. Other owners' eligible copies of the same design remain visible.
- Keep binder search, inspector, recent pulls, visible counts and associated responses consistent with the viewer's filtered view. Clearly distinguish spoiler-filtered personal view counts from actual team competition totals without disclosing hidden identities.
- Preserve true team scoring and the competitive inventory regardless of individual reveal state. A separate captain view may intentionally show available competitive cards with a clear spoiler warning; sealed Joker cosmetics must remain secret there too.
- Trades, reforges, team moves and reversals can change competitive availability independently of the personal reveal. Resolve current holdings rather than creating duplicate copies on reveal.

Rehearse two members, one unopened pack, a duplicate design, an organiser/captain view, team move and reload; ensure the unopened owner cannot discover the concealed design through unrelated API, inspector or asset responses.

## 5. Production order

1. Build Studio v0.1 layout system and neutral-art export using mockups as spacing references.
2. Finish one boss family and a secret-rare test card, then validate desktop/mobile crops and animation.
3. Add cosmetic finish and full-art metadata, visual reveal state and binder filtering without changing collection scores.
4. Implement exhaustion and finalise scoring in the league's Stage 6, followed by a small real-player rehearsal.
5. Add the optional variations counter; keep all collector fluff independent from competitive balance.

## 6. Goblin's Treasure Emporium™

Open the parody from Packs or the sealed Joker spread. Closing the shop returns to the same spread and keeps the sleeve click count. All offers and merchant buttons run the same local joke. The dialog has no payment fields, links to providers, form submission, network calls or game rewards. Its countdown restarts every ten seconds. Low-power and reduced-motion modes skip the slam.

For the release party, open the relevant paired event's shop as an organiser. Expand **Organiser · Joker release party**, select **Start cosmetic party and show link** and share the displayed link with players when announcing the release. Opening it sets a per-event celebration flag in that browser. Players using another browser need to open the link there too. Local demo mode provides a reversible preview.

The link is cosmetic and anyone can reproduce it. It cannot change a card or verify a release. The shop also understands a future `jokersReleased` flag on the event. The authenticated release and concealment work in section 3 is still separate.
