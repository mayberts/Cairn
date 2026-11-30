# 2. Packs are organised as games with modes, and maps are optional and plural

Date: 2026-11-30. Status: accepted.

## Context

Cairn is meant to become a multi-game companion. The first release had one flat pack per game mode (`rdr2`, `rdr2-online`), and each pack required exactly one tiled map. The next games in view are like Stardew Valley:

- many separate location maps (farm, town, mines, island), each a single image rather than a tile pyramid;
- tracking that is mostly checklists (bundles, museum, fish, recipes, friendships) rather than map markers;
- copyrighted map images that cannot go in this repo.

Progress is also about to gain a second item type (story checklist entries), and keys saved by users are expensive to change later.

## Decision

1. **Game level.** A game pack is `packs/<game>/game.yaml` plus one directory per **mode**. Platform ids, sources and maps belong to the game. Categories, markers and progress belong to the mode.
2. **Maps.** A game has zero or more maps, each either a tile pyramid or a single image. An image can be a file in the game's `assets/` folder, so users can supply map images themselves. A marker names its map, defaulting to the mode's first.
3. **Typed item keys.** Progress keys carry an item-type prefix (`marker:<category>/<id>`), so checklist entries and later item types share one progress table.
4. **Format version.** `game.yaml` declares `format: 1`. Cairn rejects formats it does not know, and migrates the unversioned first-release layout automatically (see docs/pack-format.md).

## Consequences

- The API is scoped by game and mode: `/api/games/{game}/modes/{mode}/...`.
- Packs from the first release, and progress saved against them, are migrated at startup without losing data. `previous_ids` maps old ids to new modes, and also covers future mode renames.
- A checklist-only game is a game with no maps. The UI shows its categories and progress without a map.
- Deferred: a library home page, per-game themes, multi-dimensional filters such as Stardew's season, weather and time (the single `variant` covers RDR2 Online cycles), non-binary progress such as friendship hearts, and save-file importers. The typed keys and format version leave room for each.
