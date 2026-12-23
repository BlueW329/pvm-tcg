# Card finish variations

**Design proposal · Cosmetic only · Studio follow-up**

## Goal

Make duplicate copies of a card feel personal and collectible, as in physical TCGs, without changing their gameplay value. The base set still has 280 unique illustrations (52 faces × five materials, plus 20 Jokers). Finish variations reuse the relevant illustration; they do not replace distinct tier artwork.

## Two independent finish choices

| Coverage | Effect |
| --- | --- |
| Normal | No animated foil. |
| Holo | Foil inside the artwork area. |
| Reverse holo | Foil on the surrounding card face, not the artwork. |
| Full holo | Foil across eligible face regions. |

Keep text, rank, suit and collector number legible in every case. Coverage masks should adapt to framed and full-art layouts independently.

| Pattern | Visual direction |
| --- | --- |
| Traditional | Smooth iridescent sweep. |
| Cracked ice / facet | Angular, fractured reflections. |
| Galaxy / cosmos | Stars and scattered points of light. |
| Etched | Fine metallic engraving on a mostly matte surface. |
| Gilded | Raised-looking reflective gold filigree. |
| Ripple | Concentric waves of light. |
| Textured | Embossed-looking scales, feathers, armour or stone. |
| Double rainbow | Two overlapping spectral sheens. |
| Rune / sigil | Repeating original rune motifs, emblems or boss-themed symbols visible when tilted. Rare motif variants can be especially collectible. |

Reuse the existing Studio foil presets where practical. Define a finite, curated list of allowed coverage/pattern combinations; not every combination needs to exist. Normal has no pattern. Rarity and odds for cosmetic finishes are undecided. Material tier and finish are separate.

Inspirations: [MTG etched and textured foil](https://magic.wizards.com/en/news/feature/collecting-double-masters-2022-and-product-overview), [gilded foil](https://magic.wizards.com/en/news/feature/behind-scenes-streets-new-capennas-stylish-booster-fun-2022-04-07), [ripple and double rainbow foil](https://magic.wizards.com/en/news/feature/collecting-modern-horizons-3), [Pokémon patterned parallel foil](https://press.pokemon.com/en/MEDIA-ALERT-Pokemon-Trading-Card-Game-Scarlet-VioletPrismatic-Evolutio). Develop original PvM motifs.

## Implementation direction

- Keep one neutral art asset per design ID. Store layout-aware coverage masks and shared pattern textures separately from the artwork, and render overlays at runtime.
- Proposed copy-level metadata: stable finish ID, mask/pattern ID, optional deterministic placement seed, and finish rule version. Preserve the existing permanent design ID and copy ID.
- Assign the finish once when awarding the copy; replays, reopening packs, trades, and recovery must preserve it. For paired personal/team awards, decide and document whether finishes mirror before implementing.
- Make the renderer compatible with existing exports and old copies; retain prior rule versions. Use the existing single active foil canvas and low-power/reduced-motion behaviour. A static preview should still distinguish finish variants.
- No changes to card rank, suit, material, rarity-based gameplay, pack eligibility, binder scoring, poker, standings, trades, or reforging mechanics based on finish. Treat finishes as cosmetic only.

## Later binder follow-up

Add a small optional **Variations obtained: X / Y** counter, per card face/design in the inspector and optionally as a separate binder collection summary. X counts distinct legitimately obtained finish variants (not copies or random placement seeds); Y is the finite number available under the published variant catalogue. Do not mix this with standard slot completion or competitive points. A repeated finish does not increment X. Invalidated awards must not grant cosmetic credit. Decide whether to retain historical discovery after trading separately from currently owned copies.

Prototype one five-tier boss family and one Joker first. Preview normal, holo, reverse and full coverage at desktop and mobile binder sizes. Test readability, duplicate counting, persistence, replay, trade, and recovery before scaling to the whole set.
