# Cairn: notes for agents

Self-hosted game progress tracker. Read README.md first, then docs/pack-format.md.

- Layout: `cairn/packs.py` (pack loading, validation, marker editing), `cairn/progress.py` (SQLite found-set and roll-up), `cairn/app.py` (FastAPI routes plus static UI), `web/` (vanilla JS plus bundled Leaflet 1.9.4), `packs/` (game data), `tools/` (importers).
- Run the tests with `uv run --group dev pytest`. Every pack under `packs/` must load, and a test enforces this.
- The app is a generic renderer: game-specific knowledge belongs in packs, not code.
- Data sources: never scrape or reuse MapGenie / rdr2map.com data or tiles. Record the licence of any new source in `docs/research/` and in the pack's `sources`.
- Decisions are recorded in `docs/adr/`. Cairn is standalone and independent of Pantheon (ADR 0001).
- Before adding a dependency, check it against its upstream docs.
