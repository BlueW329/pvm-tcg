# Team events and daily hands

For the two-week format, see the [current design proposal](league-design.md) and [playable league](league.md).

> Future phase. Follow the [MVP delivery plan](roadmap.md) first.

## Long-term goal

Automate the journey from a player's RuneScape 3 drop to a scored team hand. A verified drop earns progress towards a personal pack. Cards from that pack build both the player's collection and their team's event binder. Each team plays one poker hand per day from cards acquired during the event. Daily hand points accumulate on the event leaderboard.

This is the target experience. The current alpha demonstrates card editing and inspection. The tracker, pack service, team binder and scoring engine are planned.

## What players see

| View | What it answers |
| --- | --- |
| My drops | Which drops counted, when did the tracker last sync, and why is a record pending? |
| My packs | Which drops earned this pack, what did I pull, and what is new to my collection? |
| My binder | Which copies did I earn, which did I trade, and which belong to this event? |
| Team binder | What can we play today, who contributed each copy, and which cards have already scored? |
| Daily hand | Which five cards are selected, what will they score, who can change them, and how long until lock? |
| Standings | What did each team play, how many points did it earn, and how did the total change? |

## Event lifecycle

1. **Register.** Verify characters and assign each to one team. Close signups and freeze rosters before the first eligible drop. Publish team sizes, event dates, pack rules, trading policy and scoring version.
2. **Track.** Poll the chosen source for registered players. Save the original UTC drop time separately from the time received. Match against the event allowlist and deduplicate across retries and sources. Flag uncertain records for review. A missed poll should never silently erase progress.
3. **Award.** Credit the individual who received the qualifying loot. Link each pack to its earning records. Opening or retrying the same pack must always produce the same copy IDs. Preserve the surprise of the reveal without allowing rerolls.
4. **Collect.** The individual owns each copy. The team binder shows that same copy while eligible. There is no second transferable copy. Keep earlier cards, packs and fragments out of the event. Count duplicate designs once for collection completion and track their physical copies separately for play.
5. **Play.** The team selects a daily hand from its eligible event inventory. Show a preview, allow changes until lock and keep other teams' selections private. Publish all hands and points together after scoring.
6. **Close.** Reconcile pending drops, finish the last round, freeze trades and archive standings, daily hands and contributions. Preserve the personal collection. Keep a correction history if an organiser resolves a dispute.

## Suggested pilot rules for playtesting

These defaults are proposals. Confirm them before opening signups.

- **Clock.** Use [RuneScape daily reset](https://runescape.wiki/w/Clock_(interface)) at 00:00 UTC. A day includes its opening timestamp and excludes the next midnight. Submit any time during the day. Nobody has to log in at reset. Start and end on reset boundaries for the pilot.
- **Pack timing.** Generate pack contents automatically on award. An unopened pack still contributes to the team pool. The owner can replay the reveal later. This changes the earlier click-to-roll proposal for event packs only.
- **Daily selection.** Members suggest cards. A captain or delegate locks the final selection. If no valid selection exists, automatically play the highest-scoring legal hand available. With fewer than five legal cards, score zero and carry them forward. Test whether teams can field a hand on day one.
- **Reuse.** Cards can carry over from earlier days of the same event. Each copy scores only once per event. Mark it played in both views without deleting the collectible. A saved draft can release a reserved card before lock. A completed play cannot.
- **Trading.** Keep any enabled trades strictly one-for-one between registered players during the event. For the pilot, limit trades to teammates. Block reserved and played copies from trading and revalidate ownership at lock. A trade must never reset a copy's played flag.
- **Multiple decks.** Ignore material when evaluating poker. Two copies of the same rank and suit cannot appear together, even across materials. Different suits of the same rank can form pairs. Aces play high or low in A–2–3–4–5. Allow at most one Elder God Joker as a wildcard for any missing legal card. No five of a kind.
- **Scoring.** Award points for the best category once per team per round. Rarity and printed prototype points give no bonus. Tied categories earn the same points. Teams tied on final points share their place in the pilot.
- **Late data.** Snapshot the playable pool at lock. A qualifying drop received late earns credit for the next open round. Flag final-day delays for review before final standings. Never silently replace a submitted hand. Enforce one scoring record per event, team and round, even if a scheduled job retries.

### Example points table

| Hand | Points | Hand | Points |
| --- | ---: | --- | ---: |
| High card | 1 | Flush | 6 |
| One pair | 2 | Full house | 7 |
| Two pair | 3 | Four of a kind | 8 |
| Three of a kind | 4 | Straight flush | 9 |
| Straight | 5 | Royal flush | 10 |

**Example.** A team saves the 8, 9 and 10 of Spades from day one. Two teammates pull the Jack and Queen of Spades on day two. The team submits all five before midnight and scores nine points for a straight flush. All five stay in their collectors' binders with a played marker. Repeating the reset job adds zero extra points.

## Decisions before the first event

| Question | Why it matters |
| --- | --- |
| How many drops or fragments earn a pack, and how many cards are in it? | Estimate the share of teams that can play on day one and every day thereafter. A three-card pack is a useful first simulation. |
| Are the cards boss-specific, mixed, or both? | Each boss maps to a fixed rank and suit. A pack of three materials for one boss could give three copies of the same poker card. Try one encounter card and two mixed draws. |
| How do Prismatic fragments and direct Joker rolls work in packs? | Rolling per card rather than per pack changes the effective odds. Keep the existing single-card probabilities separate until tested. |
| How do we balance team sizes, high-volume bosses and alts? | Compare equal teams and daily earning caps. Measure the effect of one very active player on the whole event. |
| Can trading change permanent ownership or cross team boundaries? | Define what survives the event and how to prevent last-minute transfers from deciding the result. |
| What happens during a tracking outage? | Set a review deadline, evidence standard and rule for pausing a round for all teams. |

Use synthetic drops to test the full sequence before selecting an integration. Review [Jagex's rules on games of chance](https://legal.jagex.com/docs/rules/rules-of-runescape) and [fan content policy](https://legal.jagex.com/docs/policies/fan-content-policy) before launch. The proposed pilot has no stakes, paid packs, entry fees or prizes. Get clarification before tying in-game rewards to random draws or hands.
