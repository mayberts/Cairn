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
- **Used (tools/import_gta6_gtavimap.py, 1,477 entries, each with a pin):**
  - collectibles: cocaine flamingos (125), doubloons (99) and luxury watches (39);
  - collectible cards: 18 sets, 482 cards;
  - magazines: style (28) and tattoo (17);
  - WAiNK scans: landmarks (31), curiosities (35), sculptures (23), No Flusher tags (15) and
    Peewees billboards (4);
  - Geographies of Trash (112);
  - diving: underwater discoveries (33) and Kenton's treasures (7);
  - odds and ends: book swaps (7), 1010 murals (5), playlist flyers (7) and meditations (11);
  - stunts: stunt jumps (130), base jumps (25), Knife Flights (40) and Under the Bridges (202).
- **Notes.** Each entry and its pin say the nearest area (the closest district in `regions.json`).
  749 also say where exactly to look, from the `base.<key>.hint` strings in `locales/en.json`:
  every collectible card, 38 watches, 97 Geographies of Trash pieces, 75 WAiNK scans, 20
  magazines, all 30 odds and ends and Kenton's treasures. Doubloons, flamingos and the stunt
  lists have no hints. Wiki-style `[[links]]` become plain text, and a "see this [[link]]"
  sentence is dropped. The `marker_desc` lines for flamingos, Knife Flights and Under the
  Bridges are the categories' descriptions in `mode.yaml`. A few hints name a chapter or a
  mission, saying when the item can be reached; no hint names an ending or reveals a story.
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

## Map (used: gtadb.org's map, via the GTA Wiki)

- **Rockstar.** Rockstar serves no GTA VI tiles (`s.rsg.sc/sc/images/games/GTAVI/map/...`
  returns 404). For GTAVIMap's tiles, see the end of this section.
- **gtadb.org.** gtadb.org hand-traced a map of Leonida. Its FAQ says "Can I reuse something I found
  on your website? Yes, you're welcome. Public domain, unless otherwise stated." The GTA Wiki's
  interactive map, [Map:GTA VI Places of Interest](https://gta.fandom.com/wiki/Map:GTA_VI_Places_of_Interest),
  uses it and says "Map tiles courtesy of gtadb.org and all contributors, licensed under CC BY 4.0."
  Cairn credits it on those terms. gtadb's own tile server (`maps.gtadb.org/tiles/...`) refuses
  requests from other sites, so Cairn doesn't load from it.
- **What Cairn loads.** The wiki hosts the map as one overview image for that interactive map:
  [File:GTA6_map_overview.webp](https://gta.fandom.com/wiki/File:GTA6_map_overview.webp), 2560 x 3313.
  `packs/gta6/game.yaml` points the browser at it. The image is never copied into this repo or the
  Docker image. It's coarse (about 7 m to a pixel), so close zoom is blurry. The wiki also hosts
  zoomed tiles (`GTA6_map_z4_*`), which a later tool could stitch into a server's own data volume.
- **Calibration.** The wiki map's units are 2 per in-game metre: x is 2 x + 24576 and y is
  2 y + 20480, with the origin at the bottom left. These are gtadb's zoom-6 pixels, less 96 and 80
  tiles of 256. The overview image is 13.6 of those units to a pixel. Fitted on the 461 points both
  maps have (stunt jumps, Under the Bridges, Knife Flights, landmarks, curiosities and sculptures),
  the scale came out at 2.000 to 2.001, and the offsets within 8 units of those round numbers. The
  median distance between the same thing on the two maps is about 20 m, because the two were placed
  independently. Pins land on roads, coasts and islands as expected.
- **Detailed tiles (tools/add_gtadb_map.py, server-side only).** The wiki also hosts the map as
  `GTA6_map_z6_<column>_<row>.webp`: 320 tiles of 2048 x 2048 at 1 wiki unit (0.5 m) to a pixel,
  17 columns by 22 rows from the top left, 21 MB in all (the ones missing are open sea). The
  tool lists them through the wiki API (`list=allimages`), downloads them, and cuts a Leaflet
  pyramid over the overview image's pixels: zoom 0 is the image's own size, zoom 3 is 1.7 units
  (0.85 m) to a pixel, 9,741 tiles of 256, about 47 MB. Shrunk back to the overview's size, the
  pyramid matches the overview pixel for pixel (no offset does better). The tiles stay in the
  server's data volume, like the overview, which stays on the wiki. They're credited the same way.
- **Not used: GTAVIMap's map.** It is Rockstar's in-game map art ("Map imagery: Rockstar Games"
  on the map), in PMTiles archives on the author's paid CDN (`map-tiles.b-cdn.net/assets/gtavi/`).
  The "Use of data and source code" notice covers the data, not that imagery, so Cairn doesn't
  load it.
