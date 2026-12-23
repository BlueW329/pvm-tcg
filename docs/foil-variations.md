# Card finish variations

**Design specification · Cosmetic only · Finish rule `finish-v1`**

## Goal

Make duplicate copies of a card feel personal and collectible, as in physical TCGs, without changing their gameplay value. The base set retains 280 unique illustrations (52 faces × five materials, plus 20 Jokers). Finish variations reuse the relevant illustration; they do not replace distinct tier artwork.

## Two independent finish choices

| Coverage | Effect |
| --- | --- |
| Normal | No animated foil. |
| Holo | Foil inside the artwork area. |
| Reverse holo | Foil on the surrounding card face, not the artwork. |
| Full holo | Foil across eligible face regions. |

Text, rank, suit and collector number remain legible in every case, with coverage masks adapting independently to framed and full-art layouts.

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
| Rune / sigil | Repeating original rune motifs and boss-themed symbols visible when tilted. |

## Implementation decisions (`finish-v1`)

- **Curated finite catalogue:** Standard designs use 10 curated `coverage × pattern` variants (`normal`, `holo-traditional`, `holo-galaxy`, `holo-cracked-ice`, `reverse-etched`, `reverse-ripple`, `reverse-rune-sigil`, `full-textured`, `full-gilded`, `full-double-rainbow`). The 17 eligible Bronze chase faces (Aces, Kings, Queens, Jacks, and `7♥`) add 5 full-art chase variants (`15` total). Revealed Prismatic Jokers use 5 premium variants.
- **Paired award mirroring:** Cosmetic finishes are deterministically derived once from the collector's 32-byte server draw seed, pack ID, slot and design, and frozen in `pack_finishes`. Paired personal and competitive slots share the mirrored finish so a player's special pull looks identical in their personal and team binders. Team reforges freeze an independent output finish in `team_finishes`.
- **Single active canvas & low-power support:** Overlays render at runtime on the single active foil canvas while respecting Low Power mode and `prefers-reduced-motion`, accompanied by a static finish badge so variants remain distinguishable without motion.
- **Variations obtained (`X / Y`):** Counts distinct legitimately obtained variant IDs per design against the published finite total `Y`. Personal binders retain historical discovery across reforges and trades while automatically excluding invalidated/reversed awards and sealed Jokers.
