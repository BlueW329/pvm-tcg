# PvM TCG contributor notes

- Prioritise the collection MVP in docs/roadmap.md. The poker and trading design is deferred. Build the persistent flow against fixtures before coupling to a live tracker.
- Check docs/design.md and docs/roadmap.md before changing gameplay. Keep experimental rules labelled. Preserve issued card IDs when editing the catalogue.
- Use small feature branches from main and review changes before merging. Keep the prototypes usable without a frontend build or online dependencies.
- Edit renderer/card.js for shared drawing and assets/frames/palettes.js for material styles. Avoid copying code into a second standalone HTML build. Preserve the existing PvMCard API, version 1 and 2 project loading, and pvm-web-1 display format. Version breaking changes explicitly.
- Keep the 9/18-card binder idle when untouched. Use one live foil canvas per binder. Check flipping, keyboard activation, reduced motion and low power.
- Run node --test tests/*.test.cjs. For UI work run tests/smoke.html over localhost, then try paste, both crops, save, reopen, export and import. Report checks that could not run.
- Defer live ingestion decisions until Drop Log has been reassessed. No fabricated progress, player secrets, unapproved art, live event records or private exports in Git. Never trust display JSON for ownership.
- **Pre-build / pre-live gate:** Before running `deploy/package.sh`, preparing a release build, or approving a pilot/live deployment, check `docs/league-design.md` (`Known bugs to fix before build / live (TODO)`) and verify in code and tests whether every listed bug—especially over-broad round hand voiding in `backend/team_actions.py:impact`, missing `team_offers` checks in `backend/league.py:settle_before_correction`, spoiler-state resets on `offer`, `released_joker_art` fallback serving, and `datetime-local` UTC normalization—has actually been fixed. Flag any open item before proceeding.
