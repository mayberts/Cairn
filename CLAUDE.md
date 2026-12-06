# Cairn: notes for agents

Self-hosted game progress tracker. Read README.md first, then docs/pack-format.md and docs/GLOSSARY.md (use its terms).

- Layout: `cairn/packs.py` (game pack loading, validation, marker editing, upgrade from the old layout), `cairn/progress.py` (SQLite done-set per profile/game/mode, roll-up, schema migration), `cairn/steam.py` (Steam achievement sync), `cairn/auth.py` (Sign in through Steam, sessions), `cairn/onedrive.py` (fetching saves from OneDrive through Microsoft Graph), `cairn/app.py` (FastAPI routes, background sync, static UI), `web/` (vanilla JS plus bundled Leaflet 1.9.4), `packs/<game>/<mode>/` (game data), `tools/` (importers).
- Run the tests with `uv run --group dev pytest`. Every pack under `packs/` must load, and a test enforces this. Tests use a stand-in second game with two image maps and a game with no maps, so code must not assume RDR2's single tiled map.
- The app is a generic renderer: game-specific knowledge belongs in packs, not code.
- Data sources: never commit, publish or bake into an image any MapGenie / rdr2map.com data or tiles, and never scrape them. One exception: `tools/add_rdomap_styles.py --detailed` may copy RDOMap's "Detailed" tiles (credited to rdr2map.com) into a server's own data volume for the owner's personal use; they stay gitignored. Record the licence of any new source in `docs/research/` and in the pack's `sources`.
- Decisions are recorded in `docs/adr/`. Cairn is standalone and independent of Pantheon (ADR 0001). Packs are games with modes; maps are optional and plural; progress keys are typed (ADR 0002). Sync sources only add done marks and never override the player (ADR 0003). With `CAIRN_AUTH=steam`, every /api route except health/config needs a session, and the profile comes from the session (ADR 0004). OneDrive save sync uses the authorization code flow with PKCE, keeps only an encrypted refresh token and imports through the ordinary save import (ADR 0005).
- Changing the pack format means bumping `FORMAT_VERSION` in `cairn/packs.py` and adding a migration; never change saved item keys without one.
- Before adding a dependency, check it against its upstream docs.
