# Skyrim Special Edition data sources

Checked 2026-12-08.

## UESP (used)

- https://en.uesp.net/, the Unofficial Elder Scrolls Pages.
- Licence: the MediaWiki API (`action=query&meta=siteinfo&siprop=rightsinfo`) reports
  "Attribution-ShareAlike 2.5 License" (CC BY-SA 2.5; see UESPWiki:Copyright and Ownership).
  That covers the text. Images, screenshots and the map tiles on `maps.uesp.net` are the game's
  own artwork (Bethesda) and are **not** under that licence: Cairn takes none of them.
- So the generated checklists credit UESP, link every entry to the article it came from, and are
  shared under CC BY-SA 2.5 (stated in each file's header).
- Fetched with the parse API (`action=parse&prop=wikitext|revid&redirects=1`), one request a
  second, by `tools/import_skyrim_uesp.py --fetch`. Revisions used for the first import:
  Skyrim:Skill Books (3600130), Skyrim:Armor Artifacts (3503284), Skyrim:No Stone Unturned
  (3566821), plus the 90 book and 14 mask pages.

What was taken:

| Checklist | Source | Notes |
| --- | --- | --- |
| Skill books | Skyrim:Skill Books lists the 90 books (`{{Book Normal|...}}`); each book page's `{{Game Book}}` gives `skill=` and `loc=` | One section per skill (18 × 5). Notes list every copy's place; `{{Map Link}}` coordinates are dropped. |
| Dragon Priest masks | Skyrim:Armor Artifacts, "Dragon Priest Masks" | 10 base game (with Konahrik) and 4 Dragonborn. Notes are the first sentence of the mask's page, which says where it is. |
| Stones of Barenziah | Skyrim:No Stone Unturned, the locations table | The 24 Unusual Gems: place, hold, how to reach it, the related quest and whether it counts as stolen. |

Each page also carries the game's form IDs (book `id=`, mask `objectid=`, stone RefIDs), kept in
UESP's pages for a later save-file link; the checklists don't store them yet.

## Not used

- Maps: UESP's map tiles (`maps.uesp.net`) and the official map (`File:SR-map-Skyrim.jpg`,
  `{{esimage}}`) are game artwork with no reuse licence. The hold maps are `{{uespimage}}`.
- `File:SR-map-Roadmap.png` (Petrushka, public domain) was used briefly; the owner preferred the
  parchment map below.
- Steam achievements (app 489830, 75 achievements): the display names need a Steam Web API key,
  so the owner imports them with their own key using `tools/import_steam_achievements.py`.

## Map (used)

- `File:SR-map-Skyrim DE.svg` on UESP: a parchment-style vector map of Skyrim by Bart, tagged
  `{{Cc-by-sa-2.5}}` on its file page (checked through the API, 2026-12-08). 7413×5244 units,
  German labels drawn as outlined lettering.
- `images.uesp.net` answers scripts with a challenge, so the owner downloaded it in a browser.
- `tools/skyrim_map/` replaces the 48 German labels with English text (Almendra and Fondamento,
  both SIL OFL) in the same places, renders it with Chromium and cuts tiles. The committed image
  (`packs/skyrim/assets/maps/skyrim.webp`, half size) and tiles (`maps/skyrim/{0,1}/`, native and
  double size) are an adaptation, credited to Bart and UESP and shared under CC BY-SA 2.5.
- The hold crests on the map are part of Bart's drawing.

## Pins (approximate)

- No open source gives Skyrim's place coordinates: UESP keeps them in its map database
  (`gamemap.uesp.net/db/gamemap.php`), which answers scripts with a Cloudflare challenge, and
  neither UESP's place pages nor the Fandom wiki's carry them. Bart's map isn't to scale anyway.
- So `tools/skyrim_pins.py` places the masks and stones by hand in the map's units: stones inside
  a city on its crest (fanned out a little), dungeons where UESP's Place Summary `location` puts
  them ("Northeast of Whiterun / Southwest of Irkngthand"), judged against the map's cities and
  rivers. Good for "roughly here", like RDR2's treasure pins.
- The 4 Dragonborn masks are on Solstheim, off Bart's map. They are pinned on the Solstheim map
  below, at the barrow, sanctum, temple and mine each mask's page names.

## Solstheim map (drawn for Cairn)

- No free map of Solstheim was found. UESP's Solstheim maps (`User-Roger-Solstheim Map*.jpg`) are
  tagged `{{uespimage}}`: built from Bethesda's game images, so not usable here. Bart drew no
  Solstheim map, and Wikimedia Commons has none.
- `tools/skyrim_map/solstheim.py` draws a schematic one in Bart's colours and lettering. Places are
  set from the `location` field of UESP's Place Summaries ("Southeast of Raven Rock / Northwest of
  Hrodulf's House"); the coastline, trees and peaks are invented and only suggest the snowy north
  and the ash-covered south. The output takes CC BY-SA 2.5 like the UESP text it draws on.

## Save files (later)

Skyrim SE saves (`.ess`) start with `TESV_SAVEGAME`, version 12, and compress the body with LZ4
(block) when `compressionType` is 2. Books read are change forms of type BOOK with flag `0x40`
(CHANGE_BOOK_READ); quest stages are QUST change forms with `0x80000000`. FallrimTools
(Apache 2.0) documents the layout. Not implemented yet.
