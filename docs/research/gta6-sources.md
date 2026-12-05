# Grand Theft Auto VI: sources

GTA VI is console-only so far. There's no Steam app to sync achievements from, so every
entry is ticked by hand.

## GTAVIMap data (used)

- **What it is.** [GTAVIMap](https://jeanropke.github.io/GTAVIMap/) is a fan-made interactive
  map. It serves its data as JSON beside the page:
  - `data/datasets.json` lists the files;
  - the files themselves are `data/gtavi/native-*.json`;
  - names and descriptions are in `locales/en.json`;
  - area names are in `data/gtavi/regions.json`.
  The data was recovered from the game's files. Positions are in-game coordinates, in metres. The
  site notes that some positions are estimated and that some things depend on game progress.
- **Licence.** The site's "Use of data and source code" notice reads: "You may reuse the data
  collected by GTAVIMap, subject to the rights of the game's owners. Reusing or redistributing the
  site's original source code requires the author's permission." Cairn uses only the data. It takes
  none of the site's code, map tiles or screenshots. This permission applies to GTAVIMap only. The
  same author's RDR2 map (RDRMap) gives none, so the rule against committing RDRMap data still
  stands.
- **Used (tools/import_gta6_gtavimap.py, 1,476 entries):**
  - collectibles: cocaine flamingos (125), doubloons (99) and luxury watches (39);
  - collectible cards: 18 sets, 481 cards;
  - magazines: style (28) and tattoo (17);
  - WAiNK scans: landmarks (31), curiosities (35), sculptures (23), No Flusher tags (15) and
    Peewees billboards (4);
  - Geographies of Trash (112);
  - diving: underwater discoveries (33) and Kenton's treasures (7);
  - odds and ends: book swaps (7), 1010 murals (5), playlist flyers (7) and meditations (11);
  - stunts: stunt jumps (130), base jumps (25), Knife Flights (40) and Under the Bridges (202).
- **Ids and names.**
  - Entry ids are the data's own keys, so a later import with map pins can tie each pin to its
    entry.
  - Entries the data doesn't name (flamingos, doubloons, murals, book swaps, playlist flyers) are
    numbered.
  - Every entry's notes give the nearest named area, from the data's own positions.
- **Left out:**
  - meteorites (305, mostly unnamed) and scoop containers (309, loot that needs a tool);
  - the "Magazines, Books & Comics" set (92 markers for a set of 27, which is unclear);
  - mission-linked sets and gang operations, which may spoil the story;
  - vehicles, shops and services;
  - Wyman's Cars (Ultimate Edition only).

## Map (not yet)

Rockstar serves no GTA VI tiles. `s.rsg.sc/sc/images/games/GTAVI/map/...` returns 404.
GTAVIMap's tiles are PMTiles archives on the author's own CDN (`map-tiles.b-cdn.net`). The data
permission doesn't clearly cover them, and Leaflet can't read PMTiles without another library.
So the pack has no map for now. Because the data holds in-game coordinates, pins can be added
from the same import once a map source is settled.
