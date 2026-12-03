# jeanropke/RDR2CollectorsMap: licence, schema and coverage

Checked 2026-11-30 against a shallow clone of https://github.com/jeanropke/RDR2CollectorsMap (`master`).

## Licence

- `LICENSE` is the Unlicense, a public domain dedication covering the repository, including `data/` (coordinates) and `langs/` (strings). Cairn imports only those.
- **Map tiles are not covered.** `assets/js/map.js` defines four tile layers:
  - default: `https://s.rsg.sc/sc/images/games/RDR2/map/game/{z}/{x}/{y}.jpg`, Rockstar's own web map tiles, credited to Rockstar Games;
  - "detailed": hosted on a jeanropke CDN but credited to rdr2map.com (MapGenie), which is proprietary. **Never commit or publish.** At the owner's decision (2026-12-02), `tools/add_rdomap_styles.py --detailed` may copy them into one server's own data volume for personal use, credited to rdr2map.com; off by default.
  - "dark" and "black": community tiles credited to TDLCTV and AdamNortonUK, licence unknown. RDOMap's README offers them for download in one archive (`https://map-tiles.b-cdn.net/files/rdr3%20tiles%20-%20webp.zip`, 120 MB: `webp/{black,darkmode,detailed}/{z}/{x}_{y}.webp`, zoom 1-7, 9,729 tiles each). `tools/add_rdomap_styles.py` copies `darkmode` and `black` (and `detailed` only with `--detailed`) into one server's data volume, for personal use; nothing from the archive is committed.
- Cairn links to Rockstar's tiles at runtime and stores none in the repo.

## Coverage: Red Dead Online, not story mode

| File | Content | Story mode? |
|------|---------|-------------|
| `items.json` | `{category: {cycle 1-6: [{text, lat, lng, video, ...}]}}` for 17 Collector role categories (arrowheads, coins, eggs, bottles, heirlooms, flowers, tarot suits, jewellery, fossils, random spots). The same `text` appears in every cycle at a different place. | No (RDO Collector role) |
| `treasures.json` | 29 RDO treasure maps: centre `x`/`y`, radius, candidate locations | No |
| `animal_legendary.json` | 28 RDO legendary animals (`mp_animal_*`) with spawn time and weather | No |
| `fasttravels.json` | 15 fast travel posts in towns | Positions yes (as town landmarks) |
| `geojson/*.json` | State borders and railroads (LineStrings) | Yes; not imported yet |
| `cycles.json`, `weekly_sets.json`, `nazar.json` | RDO daily cycle, weekly set and Madam Nazar schedules | No |

Coordinates: `items.json` uses `lat`/`lng`; the other files use `x` = lat and `y` = lng. Everything shares Rockstar's tile pyramid under `CRS.Simple`, zoom 2–7, centre `[-70, 111.75]`.

English names: `langs/en.json`, keyed `<text>.name` (with any trailing `_N` index dropped) and descriptions `<text>_<cycle>.desc` or `<text>.desc`.

## Story mode gap

The story-mode collectibles (cigarette cards, dinosaur bones, dreamcatchers, rock carvings, story treasure hunts, legendary animals and fish, hidden weapons) are not in this data. There is no clean open source of their coordinates. MapGenie has them but is proprietary. Cairn's approach is to place them in the app (edit mode) as they are found, and commit the resulting YAML.

Category totals in `packs/rdr2/story/mode.yaml` (30 bones, 20 dreamcatchers, 10 carvings, 144 cards, 16 legendary animals, 13 legendary fish) come from general game knowledge and are marked `# verify`.

## Marker notes (2026-12-01)

Besides each item's own `.desc`, the Collectors Map shows a second description line, chosen in `assets/js/marker.js` (`secondaryDescriptionKey`). The importer reproduces it:

- random arrowheads, coins, fossils and jewellery: `<category>_random.desc` ("This spot gives you a random Fossil.");
- random spots: `map.random_spot_shovel.desc` for `tool` 1, else `map.random_spot_metal_detector_<type>.desc` (chest or shallow);
- eggs: `map.egg_type.tree`, `.stump` or `.ground` by species;
- flowers: `map.flower_type.night_only` (agarita, blood flower) or `.bush` (creek plum). Other flowers have no text.

The item's `tool` field (1 = shovel, 2 = metal detector) adds "Needs a shovel." or "Needs a metal detector.". The map's in-app link placeholders (`{int.….link}…{int.end.link}`) and the "For more information…" clauses around them are dropped. Fast travel points have no text upstream.

## Trappers (used)

Story mode has five trappers, per the game's own Story scripts (creativewild/rdr2-scripts-decompiled,
facts only): the Saint Denis shop (`shop_sdn_trapper`) and four wilderness trappers, each with a
script (`bigvalleytrapper`, `dakotarivertrapper`, `roanoketrapper`, `talltreestrapper`) and a
region (`REGION_BGV_BLACKBONEFOREST_TRAPPER`, `REGION_BGV_DAKOTARIVER_TRAPPER`,
`REGION_ROA_TRAPPER`, `REGION_TAL_TRAPPER`). The scripts share one template and hold no
positions of their own. RDOMap's `data/shops.json` (key `trapper`) has six positions, recorded in
Red Dead Online, coded `sdn`, `bgv_1`, `bgv_2`, `roa`, `tal` and `cho`; the first five match the
Story trappers by region (`bgv_1` is the western one, Blackbone Forest; `bgv_2` by Riggs Station,
Dakota River). `cho` (Cholla Springs, near Tumbleweed) has no Story script and is left out.
They are `packs/rdr2/story/markers/trappers.yaml`, a landmark category.

## Shops and services (used)

`tools/import_rdr2_shops.py` turns RDOMap's `data/shops.json` (Unlicense) into twelve landmark
categories in a "Services" group: barbers, butchers, doctors, fences, general stores, gunsmiths,
photo studios, post offices, saloons, stables, bait and tackle, tailors. The positions were
recorded in Red Dead Online, so each shop is kept only if its code (`shop_val_gunsmith` and so
on) appears in the game's decompiled Story scripts. All 62 shops of those kinds do (2026-12-03);
the codes that don't are Online-only (`honor`, `harriet`, `wardrobe`) plus the wilderness
trappers, which the Story scripts name by region instead (see Trappers above). Place codes
(`val`, `sdn`, `thl` …) are turned into names by the importer's `PLACES` table.

## Compendium spawn locations (used)

`tools/import_rdr2_compendium_locations.py` reads two more RDOMap files (Unlicense, commit
`edae49df`, 2026-11-14) into `packs/rdr2/story/checklists/{animals,horses,plants}.locations.json`:

- `data/animal_spawns.json`: 152 spawn groups, about 71,000 static spawn points (`x` = lat,
  `y` = lng, Cairn's RDR2 map units). A group is a kind of spawn point, not a species
  (`ANIMALS_DUCKS` spawns mallards and Pekin ducks), so the importer's `SPAWN_GROUPS` table maps
  each group to the compendium entries it can produce. Groups for poisoned, rabid, spirit and
  generic animals are left out, and so are legendary animals, which have their own markers.
  146 of 178 animals and 10 of 19 horse breeds (the `ANIMAL_HORSE_WILD_*` groups) get points.
- `data/plants.json`: 31 plants, about 6,300 points; 30 match the story compendium (the
  Online-only one is skipped). Orchids are not in it; they have their own markers.

These are **Red Dead Online** spawns. The world is the same as Story mode and most spawns
match, but not all (Online has no Guarma). Points within 0.25 map units of one another are
merged (about 23 pixels at the closest zoom), which leaves about 75,000 animal points.
