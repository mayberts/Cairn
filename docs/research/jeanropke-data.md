# jeanropke/RDR2CollectorsMap: licence, schema and coverage

Checked 2026-11-30 against a shallow clone of https://github.com/jeanropke/RDR2CollectorsMap (`master`).

## Licence

- `LICENSE` is the Unlicense, a public domain dedication covering the repository, including `data/` (coordinates) and `langs/` (strings). Cairn imports only those.
- **Map tiles are not covered.** `assets/js/map.js` defines four tile layers:
  - default: `https://s.rsg.sc/sc/images/games/RDR2/map/game/{z}/{x}/{y}.jpg`, Rockstar's own web map tiles, credited to Rockstar Games;
  - "detailed": hosted on a jeanropke CDN but credited to rdr2map.com (MapGenie), which is proprietary. **Do not use.**
  - "dark" and "black": community tiles credited to TDLCTV and AdamNortonUK, licence unknown.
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
