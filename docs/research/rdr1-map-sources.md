# Red Dead Redemption (2010): open map and marker sources

Checked 2026-11-30. The question: is there an openly licensed source of (a) a map image or tile set and (b) map marker coordinates for collectibles and points of interest in **Red Dead Redemption** (2010; PC release 2024, Steam app 2668510), including *Undead Nightmare*, that a Cairn pack could use? MapGenie (mapgenie.io, rdr2map.com and similar), IGN maps, and anything derived from them are ruled out.

## Summary

| Need | Usable open source? | Notes |
|------|---------------------|-------|
| Map image or tiles | **No** | No openly licensed image of the game map was found. The one CC-licensed map, JFlynnXYZ/RDR_DetailedGameMap (CC BY 4.0), is traced from Rockstar's in-game map and says so: "In-game map and logo: ©2006-2020 Rockstar Games. All rights reserved." No Rockstar-hosted RDR1 web map was found (Rockstar's hosts were unreachable from here). |
| Treasure hunts (9 + 5 *Undead Nightmare*) | **No coordinates** | Red Dead Wiki has text directions and named places (CC BY-SA). Its map crops have no licence. |
| Gang hideouts | **Approximate, names only** | Wiki lists them by place name. 3 are positioned on the wiki's Nuevo Paraíso interactive map (CC BY-SA, game-derived image). Some (Fort Mercer, Gaptooth Breach, Twin Rocks, Tesoro Azul, Nosalida) are in trainer teleport lists. |
| Strangers start points | **No** | Wiki text only. |
| Legendary animals (4 SP + 4 MP DLC) | **No coordinates** | Wiki names a place per animal (for example Khan the Jaguar at Ojo del Diablo). |
| Plants / herbs | **No** | Nothing found. |
| Ambient challenge items, outfit pieces | **No** | Nothing found. |
| *Undead Nightmare*: graveyards, towns to save, unicorn, four horses | **No coordinates** | Wiki text only. The unicorn is described as "northwest of Torquemada and northeast of Diez Coronas". |
| Town and place positions (for calibration) | **Yes, small** | 29 towns and landmarks in world coordinates in connor-ms/RDR-Trainer (GPL-3.0); 9 in TheRouletteBoi/RedDeadRedemption_PS3 (MIT). Enough to fit a world-to-image transform (see [Coordinate conversion](#coordinate-conversion)). |

In short, there is no RDR1 equivalent of jeanropke's RDR2 data. A Cairn RDR1 pack would be a checklist, optionally with markers placed by hand in edit mode. A map would need an image the user supplies themselves, or one Cairn links to and does not ship.

## Candidates

| Candidate | Contents | Licence (covers data?) | Provenance | Verdict |
|-----------|----------|------------------------|------------|---------|
| [JFlynnXYZ/RDR_DetailedGameMap](https://github.com/JFlynnXYZ/RDR_DetailedGameMap) | One A3 vector map (Illustrator/PDF, 13.8 MB) with towns, roads, hideouts, gold (treasure) locations, animals, legendary animals | CC BY 4.0, repo-wide. The map itself says the in-game map is Rockstar's, all rights reserved. | "Auto-traced image of the RDR background" (README) | **Not usable as an open map.** The licence covers Flynn's additions, not Rockstar's traced base. No coordinates, only placed icons. |
| Red Dead Wiki `Map:Nuevo Paraíso Interactive Map` | 33 place markers (3 hideouts, 2 towns, 7 settlements, ...) in pixel coordinates on a 1470×700 image | Wiki text CC BY-SA. The image file has no licence or source. | Hand-placed by an editor (2026) | **Marker positions only as approximate place pins, for Mexico only.** The image is not usable. |
| Red Dead Wiki pages (Treasure Hunter Challenges, Gang Hideouts, Strangers, Legendary Animals, Unicorn, Four Horses, Undead Treasure Hunter, Outfits, ...) | Text directions, named places, counts | CC BY-SA | Editors | **Text only.** Usable for checklist entries with credit. |
| Red Dead Wiki map images (`Mainmap.jpg`, `RDR-World_Map.jpg`, `Rdr-strangers.jpg`, per-location `…Map.png` crops, treasure map scans) | Scans and screenshots of the game map | None stated, `{{None selected}}`, or `{{Self}}`/`{{PD}}` on a screenshot | Game screenshots and the boxed paper map | **Not usable** (Rockstar's imagery; licence tags on screenshots are not credible). |
| [connor-ms/RDR-Trainer](https://github.com/connor-ms/RDR-Trainer) `src/mods/teleport.c` | 29 teleport points (towns, Benedict Point, Lake Don Julio, Serendipity's Wreck, ...) | GPL-3.0, repo-wide | Recorded in-game | **Usable for calibration.** Copying the list into a pack would arguably bring GPL terms. Not a marker source. |
| [TheRouletteBoi/RedDeadRedemption_PS3](https://github.com/TheRouletteBoi/RedDeadRedemption_PS3) `src/Submenus.cpp` | 9 teleport points | MIT | Recorded in-game | Usable for calibration; too few to be markers. |
| [Foxxyyy/CodeX.Games.RDR1](https://github.com/Foxxyyy/CodeX.Games.RDR1) `RDR1Map.cs` | 23 town spawn points in world coordinates; a game-file viewer | **None** | Game files | Not usable (all rights reserved). Agrees with the trainer data. |
| [Foxxyyy/Random-Game-Stuff](https://github.com/Foxxyyy/Random-Game-Stuff) | `rdr_map_wtb_bounds.png` (6144×4608 game map with terrain-tile grid), sector and layout name lists | **None** | Game map and files | Not usable. |
| [dubrovskiy-yevhen-stakelogic/rdr1-quest](https://github.com/dubrovskiy-yevhen-stakelogic/rdr1-quest) `native/src/stereo/Teleport.h` | Town teleports | MIT | Copied from connor-ms/RDR-Trainer (comment at line 131) | Not a new source; the GPL list it copies keeps its GPL terms. |
| [Red-Mods/RDRMP-Docs](https://github.com/Red-Mods/RDRMP-Docs) | 140 world-sector and 391 child-sector names, natives | MIT | Game files | No coordinates. |
| Red-Mods/RDR2-Decompiled-Scripts (despite the name, RDR1 scripts) | Decompiled game scripts (treasure, zombie, hideout scripts with coordinates) | None (repository); the content is Rockstar's code | Game files | **Not used or downloaded.** Same rule as for RDR2: no game-file extracts. |
| [salty-max/hundo](https://github.com/salty-max/hundo) `apps/rdr` | RDR1 100% checklist text (missions, Strangers, outfits, hideouts, ...) | **None** | Compiled from ireddead.com and PowerPyx (`sources.ts`) | Not usable; no coordinates. |
| [deomkds/rdr-checklist](https://github.com/deomkds/rdr-checklist) | RDR1 100% checklist (one HTML file) | GPL-3.0 | Not stated | No coordinates. |
| GLITCHEDMATR1X/XeniaLive `rdrmp_world_manifest_v8.json` | Sector names copied from RDRMP-Docs | Xenia's BSD licence | — | No coordinates. |
| GitLab (`search=red dead redemption`, `rdr1`, `undead nightmare`, `reddead`) | nothing RDR1 | — | — | Nothing found. |

## Details

### JFlynnXYZ/RDR_DetailedGameMap

- Cloned at `a995fea94a6b7b6f0f3a05c971dfa69624e35799` (2020-07-20, the last of 4 commits, all 2020-07-20).
- **Files:** `01_source/RDR_DetailedGameMap.ai` (a PDF 1.5 file, 1417×1069 pt, A3), a banner PNG, Illustrator export scripts, `LICENSE.MD` (full CC BY 4.0 text).
- **README:** "a detailed Red Dead Redemption™ map that was created from a wide range of sources from the original Rockstar® game … Version 2.0 was made Creative Commons on 2020/07/17." Its notes say: "Background is using a auto-traced image of the RDR background."
- **Text on the map itself** (`pdftotext`): "In-game map and logo: ©2006-2020 Rockstar Games. All rights reserved. Initial work by JFlynnXYZ (2020). This work is licensed under a Creative Commons Attribution 4.0 International License."
- **Contents** (from the banner image): roads, paths, rails, border, hideouts, buildings, numbered gold (treasure) locations, animal-species areas, 8 legendary animals (4 single-player, 4 multiplayer DLC), and service icons (gunsmith, doctor, saloon, ...).
- The README says the map was first uploaded to the Red Dead Wiki. The wiki copy `File:Red-Dead-Redemption-Detailed-Game-Map.jpg` (9210×6513, uploaded 2020-07-20) has no licence on its file page.
- **Verdict.** Fact: the author licenses his work as CC BY 4.0 and states that the underlying map is Rockstar's, all rights reserved. Inference: the terrain is a trace of Rockstar's map, so it is not an open map. The icons are positions on a print layout, not data. Shipping it in Cairn would carry the same risk as shipping a screenshot of the game map.

### Red Dead Wiki (MediaWiki API only)

The wiki reports `rightsinfo` CC-BY-SA and runs MediaWiki 1.43.10. All reads used `api.php`. HTML pages were not fetched.

- **Interactive maps.** Namespace 2900 (`Map:`, content model `interactivemap`) holds 9 maps. Only one is RDR1: `Map:Nuevo Paraíso Interactive Map`, revision 475736 (2026-09-19, The Spartan Ghost). The others are RDR2 regions and Red Dead Online. There is no RDR1 New Austin or West Elizabeth map. The GeoJson namespace (420) is empty.
  - Format: `coordinateOrder: xy`, `origin: bottom-left`, `mapBounds [[0,0],[1470,700]]`, image `Nuevo Paraiso Map.png`. It has 7 categories and 33 markers: Regions 3, Towns 2, Settlements 7, Hideouts 3 (Rancho Polvo, Tesoro Azul, Nosalida), Bridges and Ports 4, Natural Formations 11, Etc. 3.
  - `File:Nuevo Paraiso Map.png` (1470×700, uploaded 2026-03-06) has an empty description: no source, no licence. It could not be downloaded, because the proxy blocks `static.wikia.nocookie.net`.
  - Sample entries: Chuparosa [608.3, 254.4], Escalera [160.1, 229.6], Torquemada [1407.1, 473.8]. West-to-east order matches the game. All 10 places that also appear in the trainer list fit a single affine transform (see below).
- **Category pages** (`action=parse&prop=wikitext|images`). None has coordinates. They give text directions and named places:

  | Page | Revision |
  |------|----------|
  | Treasure Hunter Challenges | 474969 |
  | Undead Treasure Hunter | 454232 |
  | Gang Hideouts | 475936 |
  | Strangers | 477595 |
  | Legendary Animals | 477568 |
  | Four Horses of the Apocalypse | 475950 |
  | Unicorn | 476739 |
  | Outfits in Redemption | 475176 |
  | Undead Nightmare Challenges | 475941 |
  | Single-player Challenges in Redemption | 475311 |
  | Locations in Redemption | 476283 |
  | Map in Redemption | 471568 |

  Examples:
  - Treasure Rank 2 is at "The Hanging Rock at the crossroads north of Armadillo".
  - Legendary animals: Khan the Jaguar at Ojo del Diablo, Gordo the Boar at Stillwater Creek, Lobo the Wolf at Tall Trees, Brumas the Bear at Nekoti Rock. The multiplayer DLC animals are Demi, Keifer, Roberto and Wilbur.
  - The New Austin main-game hideouts are Fort Mercer, Gaptooth Breach, Pike's Basin, Solomon's Folly, Tumbleweed and Twin Rocks.
  - "Locations in Redemption" says there are 94 locations.
- **Location pages** (`Ojo del Diablo` 475897, `The Hanging Rock` 455421, `Twin Rocks` 476736). The infobox gives territory, region and type (for example "Treasure #6 Location") and a map crop (`OjoDiabloMap.png`, `HangingRockMap.png`, `TwinRocksMap.png`). They give no coordinates. So the wiki can say which **named place** an item is at, but not where that place is.
- **Map images** (`prop=imageinfo|revisions|categories`):

  | File | Size | Uploaded | Licence on file page |
  |------|------|----------|----------------------|
  | `Mainmap.jpg` ("Hig-res image taken from original map") | 6546×5106 | 2010 | none |
  | `RDR-World_Map.jpg` | 2179×1588 | 2021 | none |
  | `Rdr-strangers.jpg` | — | 2015 | none |
  | `Coyote_Location.jpg` | — | — | `{{None selected}}` |
  | `Rank_4_Treasure_Location.jpg` | — | — | `{{None selected}}` |
  | `Unicorn_location.jpg` | — | — | none |
  | `Rdr_treasure_map01.jpg` (a game screenshot of the treasure map) | — | — | `{{Self}}` |
  | `Treasure_hunter_rank_9_map_location.jpg` (a game screenshot) | — | — | `{{PD}}` |

  An uploader's own tag on a screenshot of Rockstar's game does not make the image free. None of these images is usable.

### Trainer teleport lists (calibration data)

- **connor-ms/RDR-Trainer**: HEAD `bcdd67160546c6c3fa75983772690962c78c6b11` (2021-02-02). `src/mods/teleport.c` has been unchanged since `5b421a0` (2020-09-18). `LICENSE` is GPL-3.0, the repository's only licence.
  - 29 named points, as `loc.x`, `loc.y` (height), `loc.z`: Agave Viejo, Armadillo, Beecher's Hope, Benedict Point, Blackwater, Casa Madrugada, Chuparosa, Cochinay, Coot's Chapel, El Matadero, El Presidio, Escalera, Fort Mercer, Gaptooth Breach, Lake Don Julio, Las Hermanas, Manzanita Post, MacFarlane's Ranch, Nosalida, Pacific Union Camp, Plainview, Rathskeller Fork, Ridgewood Farm, Serendipity's Wreck, Thieves' Landing, Tumbleweed, Tesoro Azul, Torquemada, Twin Rocks.
  - The trainer targets the original console script engine (it was written before the PC release). The PC port uses the same world space: rdr1-quest, a PC/Android project, says "Armadillo matches our saloon spot, same world space".
- **TheRouletteBoi/RedDeadRedemption_PS3**: `7bec3ada14e11b80aaf94699f020a55559d010c5` (2024-11-14), MIT. 9 teleports in `src/Submenus.cpp` lines 84–92, for example Armadillo (-2171, 23, 2592).
- **Foxxyyy/CodeX.Games.RDR1**: `95944227352a749b511f4ed10ac09999b01101dc` (2026-10-24), no licence. `RDR1Map.cs` lines 48–70 hold 23 spawn points. They are written as (z, x, height) relative to the trainer's (x, height, z): Armadillo (2617.4, -2180.6, 20.2) against the trainer's (-2175.62, 16.31, 2613.50), about 6 m apart. This is independent agreement on the world system.
- **Sanity check.** Axes: Blackwater (far north-east on the map) is at x = 711, z = 1253. Escalera (far south-west) is at x = -4279, z = 4448. Torquemada (far south-east) is at x = 377, z = 3460. So, in these values, **+x is east and +z is south**, and y is height.

## Coordinate conversion

A world-to-image transform can be derived from known town positions. Test case: the 10 Mexican places that are in both connor-ms's teleport list and the wiki's Nuevo Paraíso interactive map. A least-squares affine fit gives:

- `px = 0.2663·x + 0.0155·z + 1253.2`
- `py = −0.0010·x − 0.2653·z + 1391.4` (pixels, origin bottom-left, 1470×700 image)

The fit is almost a pure scale (0.266 px per world unit on both axes, about 3.76 m per pixel) plus an offset, with a negligible rotation.

| Fit | Error per place (px) |
|-----|----------------------|
| All 10 places | 0.6 (Torquemada) to 26.5 (Escalera), median about 7 |
| Leave one out | 0.9 to 38.5 |

The errors are about 2–100 m. That matches the inputs: the wiki pins are hand-placed labels, and teleport points are spots near a town, not its centre.

For Cairn's image-map convention (`[-y, x]` with the origin top-left), `lat = py − height` and `lng = px`. With any map image, three or more recognisable towns from the teleport list are enough to fit such a transform. Five or more are better, spread across the map.

## Hosts

- **Reachable:** `api.github.com` (repository and code search; per-repository API calls are refused for repositories not attached to the session), `github.com` git clones, `gitlab.com` API, `reddead.fandom.com/api.php`.
- **Refused by the network proxy:**
  - Rockstar: `www.rockstargames.com`, `socialclub.rockstargames.com`, `s.rsg.sc`, `media.rockstargames.com`;
  - Wikimedia: `commons.wikimedia.org`, `en.wikipedia.org`;
  - Fandom's image CDN: `static.wikia.nocookie.net`;
  - other forges: `gitee.com`, `codeberg.org`;
  - mod and guide sites: `www.nexusmods.com`, `www.ireddead.com`, `jflynn.xyz`, `web.archive.org`, `rdr.hundo.quest`.
- **Other:** `sourceforge.net` returned 403. WebFetch could not resolve `www.rockstargames.com`, `commons.wikimedia.org` or `jflynn.xyz`.

## Not established

- **Whether Rockstar hosts an official RDR1 map** (like RDR2's `s.rsg.sc` tiles). Rockstar's sites could not be reached. A web search found no official RDR1 web map, and no such tile host turned up in any repository examined. This is unconfirmed, not ruled out.
- **Wikimedia Commons** could not be searched. It is unlikely to hold a free map of a commercial game.
- **The source of the wiki's `Nuevo Paraiso Map.png`.** It has no description and could not be downloaded to inspect.
- **Exact world positions of collectibles.** RDR1 has no equivalent of RDR2's RDOMap. The decompiled RDR1 scripts on GitHub contain coordinates (for example for treasure and *Undead Nightmare* scripts), but they are Rockstar's code and were deliberately not opened or used.
- **Whether RDR2's New Austin matches RDR1's** closely enough to reuse RDR2 data. The two are different builds of the region, and Nuevo Paraíso is not in RDR2. Not investigated.
- **Missed repositories.** Only GitHub repository and code search and GitLab project search were used. Repositories on blocked forges (gitee, Codeberg) and mod sites (Nexus Mods) were not searched.

## Recommendation

- **Fact.** No openly licensed RDR1 map image or collectible coordinate set was found.
  - The only CC-licensed map is a trace of Rockstar's map, and it says the base is Rockstar's, all rights reserved.
  - The Red Dead Wiki gives CC BY-SA text with named places for every category asked about (treasure, hideouts, Strangers, legendary animals, outfits, *Undead Nightmare* items), but no coordinates. The one RDR1 interactive map has 33 place pins in Mexico.
  - Town positions in world coordinates are available under GPL-3.0 (29) and MIT (9).
- **Inference.** An RDR1 pack can be a full checklist from the wiki's text, credited as CC BY-SA, as for the RDR2 missions. Map markers would have to be placed by players, or placed approximately at named places.
- **Recommendation.**
  1. Build the RDR1 pack (and an *Undead Nightmare* mode) as **checklist-only**. Pack maps are optional, so this needs no code changes. Take names and counts from the wiki pages and revisions listed above, and credit "Red Dead Wiki (CC BY-SA)" in `sources`.
  2. Do not ship a map image. If a map is wanted later, the safest options are:
     - an image the user supplies locally under `data/packs/`, not committed to the repository;
     - or an official Rockstar-hosted image linked at runtime, if one turns up (check once `rockstargames.com` is reachable).
     
     Do not use JFlynn's map, the wiki's map images or `Random-Game-Stuff`'s map.
  3. If a map image is added, calibrate it with the affine fit above against 5 or more towns. Use the MIT list as the shipped reference, or keep the GPL-3.0 list as an external input that is not copied into the pack. Then markers can be placed in edit mode. Approximate pins at named places (hideouts, legendary animals, treasure sites) can come from the wiki's place names plus hand placement, never from game-file extracts.

## Second search (2026-11-30)

Done later the same day, after the network allowlist was widened. It covers new projects since the 2024 PC release, the hosts that the first search could not reach, and the gaps listed under [Not established](#not-established). It does not repeat the candidates above. jeanropke's RDR1 site (`jeanropke.github.io/RDRMap`, no licence, no public repository) is still not usable; the owner has asked jeanropke for permission.

### Result

**Nothing new and usable was found.** No openly licensed RDR1 map image or tile set, and no openly licensed marker coordinates for any category asked about (treasure, hideouts, Strangers, legendary animals, plants, chests, outfits, ambient challenge items, mission starts, *Undead Nightmare* items). The recommendation above stands: a checklist-only pack, with any map image supplied by the user.

### Changes to the first search's conclusions

| First-search item | Status now |
|-------------------|------------|
| "Whether Rockstar hosts an official RDR1 map" (unconfirmed) | **Still unconfirmed, but less likely.** `rockstargames.com` is now reachable. `/reddeadredemption` is a JavaScript single-page app (3.8 KB HTML shell). `/reddeadredemption/map` returns that same landing page, and `/games/reddeadredemption/map` returns 404. On `s.rsg.sc`, the RDR2 template `https://s.rsg.sc/sc/images/games/RDR2/map/game/{z}/{x}/{y}.jpg` answers 200, but the same path with `RDR`, `RDR1`, `rdr`, `RedDeadRedemption`, `reddeadredemption` or `RDR1PC` in place of `RDR2` answers 404 at z = 0 and 1. Social Club redirects every `/games/...` path to `error.htm` from here, including RDR2's, so it proves nothing either way. The Red Dead Wiki's `Social_Club` page (via a web search) says Social Club had an RDR1 interactive map in 2010, removed with the community pages after Title Update 1.08 and the GameSpy shutdown. **No tile URL template exists to give.** |
| Wikimedia Commons (not searched) | **Searched; nothing.** `Category:Red Dead Redemption` holds only subcategories (marketing, awards, John Marston) and `Red-Dead-Redemption-Logo.svg`. A file search for `"Red Dead Redemption"` gives 72 hits (all 72 checked): event and cosplay photos, logos, audio, and one fan "concept photo". `"Undead Nightmare"` and `"New Austin" Rockstar` each give only the logo. No map. |
| Red Dead Wiki images on `static.wikia.nocookie.net` (could not be checked) | **No change.** The image CDN now answers, but licence and source live on the File pages. `prop=imageinfo&iiprop=extmetadata` returns no licence fields on Fandom (no CommonsMetadata). Description wikitext is empty for `Nuevo Paraiso Map.png` (The Spartan Ghost, 2026-03-06), `Mainmap.jpg` (Dr Kingma, 2010) and `RDR-World Map.jpg` (H. Roosevelt, 2021). So these images still have no stated source or licence. The `Map:` namespace still holds only the one RDR1 map (`Nuevo Paraíso Interactive Map`). The images themselves were not downloaded. |
| `ireddead.com` (unreachable) | **Reachable; not usable.** See below. |
| Codeberg (unreachable) | **Searched; nothing.** See below. |
| `jflynn.xyz`, `web.archive.org`, `gitee.com`, Nexus Mods | Not retried. `web.archive.org` and `gitee.com` are still blocked; Nexus Mods returns 403. |

### New candidates

| Candidate | Contents | Format and coordinates | Licence (covers data?) | Provenance | Last update | Verdict |
|-----------|----------|------------------------|------------------------|------------|-------------|---------|
| [progressbar.gg RDR1 map](https://progressbar.gg/rdr1/map/), data in `/js/rdr1-map-data.js` | 142 markers: 93 map locations, 9 treasure golds, 7 gang hideouts, 20 bounty places, 13 safehouses. No *Undead Nightmare*, Strangers, animals or plants. | `window.PB_MAP_DATA = {categories: [{id, name, items: [{id, name, x, y, place, note, img}]}]}`. `x`, `y` are **percent of `assets/rdr1/map.jpg`**, which is JFlynnXYZ's map. An affine fit against town positions could convert them, as for the wiki pins. | Page says: "Base map: Red Dead Redemption Detailed Game Map by JFlynnXYZ, CC BY 4.0, with our markers added. In-game map and logo © Rockstar Games." **No licence for the markers.** The site's DMCA page calls it "an independent, unofficial fan project" and grants nothing. | "Generated by scripts/gen-rdr1-map-data.mjs" (not public). Hand-placed on JFlynn's map. | fetched 2026-11-30 | **Not usable** (all rights reserved by default). It is also built on JFlynn's traced base, which is not an open map. |
| [DoctorSpechemen/RDR-AP](https://github.com/DoctorSpechemen/RDR-AP) (Archipelago randomizer for RDR1 PC) | Check lists: story missions with script names (`gamedata/rdr1_ap_scriptmap.txt`), Strangers, hideouts, bounties, challenges, outfits (`apworld/rdr1/Data.py`). A PopTracker pack generator. | The PopTracker "map" is a **schematic** 1200×800 picture drawn by `tools/rdr_icons.py`: three territory boxes with pins laid out on a grid (`REGION_BOX`, one pin per category per territory). It has no geographic positions. | MIT (`LICENSE`, "Copyright (c) 2026 jhastert1"), repo-wide. README: "All icons and the map in this pack are original drawings." | Mission-to-script mapping is the author's own, with a per-row confidence (`confirmed` / `high` / `medium` / `low`). | `d252607`, 2026-11-18 | **No coordinates.** Possibly useful later as an MIT cross-check of checklist names. It is not a map source. |
| [TheUnknownMurda/RDRBetterPresence](https://github.com/TheUnknownMurda/RDRBetterPresence) `src/game/Regions.cpp` | 29 town and landmark points (x, z) with a region and radius | World coordinates, the same system as the trainer lists (+x east, +z south) | MIT, repo-wide | The comment says: "Coordinates (x, z) come from community teleport tables for the PC port (connor-ms/RDR-Trainer, TheRouletteBoi/RedDeadRedemption_PS3)". The values match connor-ms's, rounded. | `212fe19`, 2026-09-27 | **Not a new source.** Most points are from the GPL-3.0 list, so an MIT label on this copy does not clean them. |
| [user-grinch/GrinchTrainer-RDR1](https://github.com/user-grinch/GrinchTrainer-RDR1) (GPL-3.0) and [GrinchTrainerRDR-SourceCode](https://github.com/user-grinch/GrinchTrainerRDR-SourceCode) (no licence) | Teleport to typed coordinates. The "Locations" tab is empty. | — | GPL-3.0 / none | — | 2024-11 | No location list. |
| RXDG14/RDR1-Basic-Trainer-Mod, jonhwickx/RDR1-Basic-trainer, Mrsuss60/NUMPAD_TRAINER_RDR1 | Trainers | Only native enums and declarations match "teleport". No named location tables. | none | — | 2024–2025 | Nothing. |
| alexusgaming/RDR1-100, pedrobini-jpg/Guia-RDR1, MateusDev58/meu-site-RD1, Rafa-Carva/Site_Red_Dead_Redemption1, Joaocxz/red-dead-redemption-, Advanced-Creation-Studio/quest-and-guides | 100% checklists or fan sites | No coordinates (alexusgaming cites PowerPyx; Guia-RDR1 is a zip; quest-and-guides is empty) | none | — | 2025–2026 | Nothing. |
| [iRedDead](https://www.ireddead.com/rdr/maps) `/rdr/maps/*` | 24 RDR1 map pages (treasure, gang hideouts, legendary animals, plants, Strangers, pickups, outfits, ...) and *Undead Nightmare* guides | **Static images** (`/content/maps/small/NNN.webp`) of the game map with icons. No Leaflet, tiles, GeoJSON or JSON. | [Copyright Notice](https://www.ireddead.com/copyright-notice) (updated 2023-11-27): "All content on iRedDead.com … is the property of iRedDead.com unless otherwise stated", and watermarked images "are not to be reproduced or used elsewhere without the inclusion of our distinctive logo." **Not an open licence.** | Game map screenshots with staff-placed icons | live | **Not usable.** |
| Codeberg (`/explore/repos?q=` for `red dead`, `rdr1`, `rdr`, `undead nightmare`, `reddead`, `redemption`; the API search returned 429) | `mycus/rdr2-missables-checklist` (RDR2), `peter87632/red-dead-desktop` (a download-bait repository), `jemiliovic/TRDR1` (1.9 KB `index.html`, description "Provant") | — | — | — | — | Nothing RDR1-relevant. |
| GitLab (added `rdr map`, `red dead`, `rdr collect`) | RDR2 projects (`PandaJah/rdr3_discoveries`, `PandaJah/redm-undead`) and unrelated hits | — | — | — | — | Nothing RDR1. |
| Steam guide [3741950197](https://steamcommunity.com/sharedfiles/filedetails/?id=3741950197) "[INTERACTIVE MAP] Red Dead Redemption (2026 UPDATED)" | A web search says it covers the base game, with *Undead Nightmare* "to be announced" | — | **Unknown** | — | 2026 | **Unconfirmed.** `steamcommunity.com` does not resolve from this session. A Steam guide is unlikely to carry an open data licence. |

### `map-tiles.b-cdn.net` (jeanropke's RDR1 tiles)

- jeanropke's RDR1 bundle (`RDRMap/assets/index-uxtoQKK-.js`) sets `cdnUrl: https://map-tiles.b-cdn.net/assets/rdr2`, game modes `base` and `undead`, and `coordinateSpace: image-pixels-v1` with constants 7152 and 5364 (apparently a 7152×5364 pixel base image). The bundle has **no attribution, copyright or licence text**, and no mention of Rockstar or any source.
- `map-tiles.b-cdn.net` is a BunnyCDN pull zone (`cdn-pullzone: 754641`). The root, `/robots.txt`, `/assets/`, `/assets/rdr2/`, and `README.md` or `LICENSE` at the root and under `/assets/rdr2/` all return BunnyCDN's 404 page. There is no directory listing.
- **No statement of origin or terms was found.** The tiles were not downloaded or viewed. Because they sit in an image-pixel space of about 7152×5364 for a game map, they are probably game-derived (an inference, not checked).

### GitHub searches run

Unauthenticated `api.github.com/search/repositories`, `sort=updated`, 50 results each: `red dead redemption map`, `rdr1 map`, `rdr map leaflet`, `undead nightmare`, `undead nightmare map`, `rdr1 pc`, `rdr collectibles`, `red dead redemption treasure`, `rdr1 coordinates`, `rdr1 mod`, `rdr1 trainer`, `rdr1`, `rdr1 script`, `rdr1 interactive`, `rdr wsi`, `red dead redemption 1`, `red dead redemption pc`, `red dead redemption checklist`, `topic:red-dead-redemption`, `topic:rdr1`. That gave about 190 distinct repositories, almost all RDR2, RedM, mod menus, translations, graphics or input mods, or spam. Every RDR1 repository that might hold location data was cloned (`--depth 1`) and searched for `treasure|hideout|unicorn|legendary|graveyard|cemetery|teleport` and coordinate triples. Only the candidates in the table had anything. Several queries (`rdr1 map`, `rdr1 coordinates`, `rdr map leaflet`, `rdr wsi`) returned no repositories at all. Code search was not used (it needs authentication).

Web searches (extended) for an official Rockstar RDR1 map, Creative Commons RDR1 maps and open collectible data, and PC 2024 coordinate dumps found only progressbar.gg, the Steam guide, RDR-AP, jeanropke, JFlynn and the wiki. None of them is an open coordinate source.

### Still not established

- **An official Rockstar RDR1 web map or tile set.** No route or tile path was found, but Rockstar's site is a JavaScript app and Social Club refused every request, so this is not proven absent.
- **The Steam guide's map and data source** (host not reachable).
- **Repositories on gitee.com and Nexus Mods** (blocked or 403).
- **Game-file extraction** (for example Red-Mods' decompiled RDR1 scripts, or the `Foxxyyy` tools) would give exact positions. It is not recommended: the content is Rockstar's, and Cairn's rule against game-file extracts applies.

## Third search: map images (2026-12-01)

Looked for an RDR1 map image that Cairn could ship or link to. Nothing usable was found.

| Candidate | Licence | Verdict |
|-----------|---------|---------|
| [brennanthenerd, "Red Dead Redemption Inspired Map"](https://www.deviantart.com/brennanthenerd/art/Red-Dead-Redemption-Inspired-Map-803130733) (DeviantArt, 2700×3300) | "© 2019 - 2026 brennanthenerd" | Not usable: all rights reserved, and an "inspired" original-character map, not the game's geography. |
| [VGCartography, "Red Dead Redemption \| Combined World Map"](https://www.deviantart.com/vgcartography/art/Red-Dead-Redemption-%7C-Combined-World-Map-992745243) (3568×2867) | "© 2023 - 2026 VGCartography" | Not usable: all rights reserved, and the terrain is "the satellite imagery map extracted by DuPzOr" (game files). |
| [ireddead.com "Map of RDR (unofficial)"](https://www.ireddead.com/rdr/images/map-of-rdr-unofficial-485) | Site copyright notice | Not usable. |
| [JFlynnXYZ/RDR_DetailedGameMap](https://github.com/JFlynnXYZ/RDR_DetailedGameMap) | CC BY 4.0, over Rockstar's traced map | As before: not an open map. |
| Wikimedia Commons | — | No RDR1 map found. |

Conclusion: the realistic options are an image the player supplies in their own data volume (not shipped), or an original schematic map drawn for Cairn.

## jeanropke RDRMap: personal-use importer (2026-12-01)

The owner reports jeanropke has said yes informally; there is still no licence. So the data is used only through `tools/import_jeanropke_rdr1.py`, which downloads it at run time into the user's own data volume. Nothing from RDRMap is committed or put in the Docker image.

What the site serves (all under `https://jeanropke.github.io/RDRMap/`):

- `data/datasets.json`: 31 datasets (20 base game, 11 *Undead Nightmare*), each a list of categories `{key, icon, marker_color, modes, collectible?, markers: [{key, x, y, z, i18nKey?, modes?}]}`. 2,199 markers in all, including 1,030 plants that appear in both modes.
- `locales/en.json`: names and descriptions keyed `<mode>.<key>.name` / `.desc`, falling back to the category key. Every marker has a name.
- Coordinates: `x`, `y` are pixels on a 7152×5364 base image (`coordinateSpace: image-pixels-v1` in the bundle). Cairn uses an image map of that size, with `pos: [-y, x]`.
- Tiles: `https://map-tiles.b-cdn.net/assets/rdr2/{base|undead}/{z}/{x}_{y}.png?v=2`, 256 px, zoom 8–13, zoom 13 native, with tile (4064, 4064) at zoom 13 holding pixel (0, 0). At zoom 12 the map is 14×11 tiles (3576×2682), at 13 it is 28×21. The importer stitches one zoom level into a JPEG per mode, downloading each tile once.

The importer folds RDRMap's categories into about 25 Cairn categories, one per dataset; plants stay one category per species. Collectibles (treasures, gang hideouts, bounties, outfit scraps, weapons, chests, supply boxes, cemeteries, town defense, rescues) count towards progress. Missions, activities, places and plants are landmarks. Story mission starts start hidden because their names are spoilers and markers have no spoiler levels.

### Pin icons and scale (2026-12-04)

- **Icons.** Each category the importer writes has an `icon` from `web/icons.js` (treasure: map, hideouts: tent, bounties: star, cemeteries: grave, and so on), so zoomed-in pins look like RDR2's. A test checks every name exists.
- **Scale.** One RDRMap pixel is one game metre, so the maps get `metres_per_unit: 1` and "What's left near here" shows distances. Checked by comparing ten towns' RDRMap safehouse and station markers with the same towns' world positions in the trainer teleport list (above, used for calibration only, nothing copied): across the 35 pairs of towns more than 1.5 km apart, world distance divided by pixel distance has a median of 1.001 (0.96–1.04, the spread being the gap between a town's teleport point and its safehouse). The importer's two RDR1 maps are drawn in that one pixel space.

### Marker notes in the personal-use pack (2026-12-01)

Every marker the importer writes now has a note (3,173 of 3,173).

- **Lookup fix.** Undead Nightmare reuses base-game items such as plants, whose text exists only under `base.` keys. The importer used to look only under `undead.` keys for those; it now falls back to `base.`.
- **No text upstream.** RDRMap has no text for story mission starts, Stranger and Survivor missions, cemeteries or towns to save. Its per-mission files (`data/missions/story_mission_N.json`) hold only routes. So these notes use what RDRMap's data and checklist labels say: who gives each mission (its category name), "Cemeteries cleared" and "Towns saved". No story details are added.
