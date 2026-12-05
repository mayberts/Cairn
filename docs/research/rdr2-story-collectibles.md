# RDR2 story-mode collectibles: open coordinate sources

Checked 2026-11-30. The question: is there an openly licensed source of map positions for Red Dead Redemption 2 **story mode** collectibles that Cairn's RDR2 pack can use? MapGenie / rdr2map.com, and anything derived from it, is ruled out.

## Summary

| Category | Usable open source? | Source |
|----------|---------------------|--------|
| Dinosaur bones (30) | **Yes** | jeanropke/RDOMap `data/singleplayer.json` (Unlicense), 30 entries |
| Dreamcatchers (20) | **Yes** | same file, 20 entries (`discoverables.json` lists 21) |
| Rock carvings (10) | **Yes** | same file, 10 entries |
| Cigarette cards (144) | **Yes, with conversion and gaps** | Z-eus/RDR2-Cigarette-Card-Location (Apache-2.0), 143 in-game world positions: 2 duplicates and 2 cards missing |
| Legendary animals (16) | **Approximate only** | RDOMap `data/discoverables.json` `sp_legendaries`: one in-game map icon per animal (16) |
| Legendary fish (13 in Cairn) | **Approximate only** | same layer: 15 fish icons. The wiki also says 15. |
| Story treasure hunts / treasure maps | **No** | nothing open found |
| Hidden / rare weapons | **No** | nothing open found |
| Strangers | **No** | nothing open found |
| Also available | Yes | RDOMap `singleplayer.json`: graves (9), wilderness chests (83), crayfish holes (17), exotics (12 orchid species plus alligator eggs). `discoverables.json`: 49 points of interest, 8 graves, about 126 place labels. |

RDOMap is the same project family as the RDR2CollectorsMap data Cairn already imports. Its positions are in the same `CRS.Simple` system, so no conversion is needed. The cigarette-card positions are in-game world coordinates. jeanropke's own code holds the formula that converts them, and it checks out against Cairn's town positions (see [Coordinate conversion](#coordinate-conversion)).

## Candidates

| Candidate | Story categories | Licence (covers data?) | Provenance | Verdict |
|-----------|------------------|------------------------|------------|---------|
| [jeanropke/RDOMap](https://github.com/jeanropke/RDOMap) `data/singleplayer.json` | bones 30, dreamcatchers 20, carvings 10, graves 9, exotics, wilderness chests 83, crayfish holes 17 | Unlicense, repo-wide (yes) | Not stated. Matches the game's own map-icon positions in `discoverables.json`. No MapGenie link found. | **Usable** |
| RDOMap `data/discoverables.json` | 16 legendary animals, 15 legendary fish, bones, dreamcatchers, carvings, graves, POIs | Unlicense (yes) | In-game map icons (2020) | **Usable as approximate areas** |
| [Z-eus/RDR2-Cigarette-Card-Location](https://github.com/Z-eus/RDR2-Cigarette-Card-Location) | cigarette cards (143 of 144) | Apache-2.0 `LICENSE` (repo-wide, so yes) | In-game x/y/z plus player heading, credited to "Z-eus, Aku, bytesizd" | **Usable with conversion and cleanup** |
| Red Dead Wiki (Fandom) pages | all, as text | CC BY-SA | Editors | **Text only, no coordinates.** Usable as descriptions. |
| [belcaik/rdr2-map](https://github.com/belcaik/rdr2-map) | everything | MIT for code only | Scrapes rdr2map.com / MapGenie | **Off-limits** |
| [anan139/outlawmap-rdr2](https://github.com/anan139/outlawmap-rdr2) | 5,101 story markers | none | Scraped from rdr2map.com / MapGenie | **Off-limits** |
| [patreiCH72/rdr2-interactive-map](https://github.com/patreiCH72/rdr2-interactive-map) | cards 144, bones, carvings, dreamcatchers, POIs | MIT for code only | Taken from rdr2map.com | **Off-limits** |
| [the0neWhoKnocks/red-dead-redemption-2-map](https://github.com/the0neWhoKnocks/red-dead-redemption-2-map) | 705 markers (cards, bones, treasure, weapons, ...) | MIT for code | Scraped from IGN's map, tiles too | **Not usable** (IGN, proprietary) |
| [Victor-Jnr/rdr2-complete-guide](https://github.com/Victor-Jnr/rdr2-complete-guide) | re-fits RDOMap pins | MIT | Imports RDOMap, then fits them to its own tile crop | Not a new source. Its notes confirm the RDOMap finding. |
| [AmogusTho/RedD2Dex-app](https://github.com/AmogusTho/RedD2Dex-app) | about 15 hand-placed pins | MIT | Not stated | Not useful (too few, unknown origin) |
| [visserdavid/RedDeadRedemption2](https://github.com/visserdavid/RedDeadRedemption2) | checklists, text only | MIT | Compiled from guides (rdr2.org, PowerPyx, wiki) | No coordinates |
| [dhsanchez/rdr2-wildlife-map](https://github.com/dhsanchez/rdr2-wildlife-map) | animal and fish spawn areas | MIT | Pinned copy of RDOMap | Not a new source |
| [blnStudio/bln_map_discoveries](https://github.com/blnStudio/bln_map_discoveries) | map-discovery hash names only | none | Game hashes | No coordinates, and no licence |
| SuperThinou/rdr2-interactive-map, gacchandres31/tropys-rdr2, SandeepSP469/rdr2-tracker and others | various | **none** | — | Not usable (all rights reserved) |

## Details

### jeanropke/RDOMap

Checked against a clone of `master` at `edae49df624b98dcaf957d1b0b965005e2174d94` (2026-11-14).

- **Licence.** `LICENSE` is the Unlicense ("This is free and unencumbered software released into the public domain…"). It covers the whole repository, including `data/` and `langs/`, as in RDR2CollectorsMap (see [jeanropke-data.md](jeanropke-data.md)).
- **README "Map Tiles" section.** It only links two zip downloads (`map-tiles.b-cdn.net/files/rdr3 tiles - webp.zip` and `- jpg.zip`) and states no licence. Like the other tile sets, these are game-derived, so **do not use them**. `assets/js/map.js` still credits rdr2map.com for its "detailed" tiles (off-limits, as before). The data files do not depend on those tiles.
- **`data/singleplayer.json`.** A list of categories, `{hash, color, key, locations: [{text, x, y}]}`, with `x` = lat and `y` = lng (the same convention as RDR2CollectorsMap's non-item files). Counts:
  - `sp_dino_bones` 30, `sp_dreamcatchers` 20, `sp_rock_carvings` 10, `sp_graves` 9;
  - exotics: 12 orchid species (10 to 30 spots each, 187 in all) and `sp_alligator_eggs` 20;
  - `sp_wilderness_chests` 83, `sp_crayfish_holes` 17.
  - English names are in `langs/en.json` as `singleplayer.<text>.name`, for example `sp_dino_bone_01` → "Heartlands Oil Field Bone Location". Dreamcatchers are just "Dreamcatcher #N".
  - Each category's `hash` field is not reliable: `sp_rock_carvings` and `sp_graves` share `0x1EA29059`.
- **History** (blob-less clone, `git log -- data/singleplayer.json`):

  | Commit | Date | Author | Change |
  |--------|------|--------|--------|
  | `b86aa31` | 2022-04-03 | jeanropke | "Added dinosaur bones" |
  | `5c7e10e` | 2022-04-03 | jeanropke | dreamcatchers |
  | `9e496e5` | 2022-04-04 | jeanropke | exotics |
  | `f8e0f9a` | 2022-04-04 | jeanropke | rock carvings |
  | `4e8e37f` | 2022-04-04 | jeanropke | graves |
  | `4ad43e0` | 2022-04-06 | Senexis | wilderness chests |
  | `7ece80c` | 2022-04-07 | Senexis | crayfish holes |
  | `00b7e95` | 2024-10-02 | Michal__d | one more wilderness chest |

  No commit message names a source.
- **Provenance.**
  - Fact: `data/discoverables.json` was added by Senexis in 2020 ("[WIP] Discoverables on map", `35bc566`; `2494466`). It holds icon placements with `width`/`height` sizes, under game-style names (`collectable_dino_bones`, `collectable_dreamcatcher`, `grave_arthur_good`, `animal_legendary_bear`, ...). The icons ship as `assets/overlays/dark/discoveries/*.png`.
  - Fact: every `singleplayer.json` bone, dreamcatcher, carving and grave lies close to a `discoverables.json` icon:

    | Category | Median distance | Maximum distance |
    |----------|-----------------|------------------|
    | Bones | 0.02 | 0.12 |
    | Dreamcatchers | 0.02 | 0.04 |
    | Carvings | 0.05 | 0.63 |
    | Graves | 0.03 | 0.15 |

    One map unit is about 64 m in-game (see below), so a median of 0.02 is about 1–2 m.
  - Inference: the story-mode positions come from the game's own map-icon (map discovery) data, refined slightly, not from MapGenie. The game names these icons `MAP_COLLECTABLE_DINO_BONES_01` and so on, as the hash list in blnStudio/bln_map_discoveries shows. This could not be proven: neither repo states a source, and MapGenie was deliberately not consulted for comparison.
  - The wiki's own exotics guide ([Duchesses and other Animals](https://reddead.fandom.com/wiki/Duchesses_and_other_Animals), revision 475531) points readers to RDOMap's Singleplayer layer.
- **Text copied from the wiki.** `langs/en.json` `map.singleplayer.sp_dino_bones.desc` repeats the Red Dead Wiki's sentence ("The search is sparked after the mission…"), which is CC BY-SA. Do not import that string as Unlicense. Write Cairn's own wording, or credit the wiki.
- **Sanity check against `packs/rdr2/story/markers/settlements.yaml`.** Bone 22 ("Roanoke Ridge Van Horn") is at [-52.28, 154.80], against Van Horn [-53.74, 156.32]. Bones 29 and 30 ("…Tumbleweed") are at [-105.39, 29.34] and [-110.98, 27.59], against Tumbleweed [-109.33, 26.83].
- **`discoverables.json` `sp_legendaries`** (Unlicense, last changed `d621b6f`, 2021-01-27).
  - Contents: 16 `animal_legendary_*` icons and 15 `animal_fish_*` legendary-fish icons. These are where the in-game map draws the icon, not exact spawn points.
  - Spot checks:
    - Bullgator [-75.63, 144.93], near Lagras [-72.64, 143.85] (Bayou Nwa);
    - Cougar [-110.21, 19.28], west of Tumbleweed (Gaptooth Ridge);
    - Moose [-27.58, 154.15] (Roanoke Valley);
    - Channel catfish [-128.22, 32.61], south of Benedict Point, as the wiki describes.
  - The wiki's Legendary Animals table lists 16 legendary animals in RDR2.
  - The wiki's [Fishing](https://reddead.fandom.com/wiki/Fishing) page (revision 471513) says "There are 15 species of fish … with each species having its own legendary version". **Cairn's `expected_total: 13` for legendary fish disagrees and should be checked.** It may count only the fish needed for "A Fisher of Fish". The wiki says the Legendary Channel Catfish can never be caught.
  - The 21st dreamcatcher in `discoverables.json`, at [-75.52, 95.40], is not in `singleplayer.json`. Victor-Jnr's notes say it falls outside their map crop. Why RDOMap leaves it out was not established.

### Z-eus/RDR2-Cigarette-Card-Location

- **Repository.** https://github.com/Z-eus/RDR2-Cigarette-Card-Location. Five commits, all by Z-eus on 2023-08-31; HEAD is `4d7b1b9529958421dcdf72d773847d806b2827cd`.
- **Licence.** `LICENSE` is the unmodified Apache License 2.0 text (the `Copyright [yyyy]` placeholder is left in). It is the repository's only licence and the repository is essentially data, so it covers the data. Apache-2.0 requires keeping the licence text and attribution when redistributing.
- **Files.** `Cigarette Card Cords.json`, `.lua` and `.txt`. Each entry has `{name: set, number: "Card #N", raw_number, coords: {x, y, z, h}}`, as strings.
- **Coordinate system.** In-game world coordinates, plus a heading `h`.
- **Provenance.** The README says "The coordinates here are the cigarette card coordinates in rdr2" and credits "Z-eus, Aku, bytesizd ([LUA/JSON convert] BCC-Scripts Owner)". BCC-Scripts is a RedM (multiplayer mod platform) script group.
  - Inference: the heading field means positions were recorded by standing at each card in-game, probably through RedM or a trainer. That is not MapGenie, which publishes no world coordinates or headings. Whether they were captured in story mode or RedM could not be established; the world coordinates are the same in both.
- **Data quality.**
  - The JSON has **143** entries.
  - Duplicates: Famous Gunslingers #12 appears twice, and Fauna #10 appears twice.
  - Missing: Flora of North America #10 and Gems of Beauty #1.
  - The `.txt` has 144 lines, but one is broken ("Fairest Flowers & Gems Of Beauty - Card #1 : Fairest Flowers & Gems Of Beauty - Card #5").
  - Set names differ from the in-game and wiki names, for example "Famous Gunslingers & Outlaws" and "The World's Champions".
  - So 140 cards are certain, and 4 need fixing in-game.
- **Sanity check after conversion.** All 143 positions fall inside lat -110.3…-28.1 and lng 24.1…158.1. Against `settlements.yaml`:

  | Card | Converted position | Nearest town |
  |------|--------------------|--------------|
  | Gunslingers #9 | [-109.72, 27.12] | Tumbleweed, 0.48 away |
  | Gunslingers #8 | [-83.11, 100.03] | Blackwater, 0.33 away |
  | Gunslingers #5 | [-83.36, 131.41] | Rhodes, 0.82 away |
  | Prominent Americans #2 | [-73.54, 144.38] | Lagras, 1.05 away |
  | Prominent Americans #4 | [-53.31, 105.00] | Valentine, 3.4 away |

  These agree with the wiki's [Prominent Americans Card Set](https://reddead.fandom.com/wiki/Prominent_Americans_Card_Set) page (revision 466863): Hardin is in Lagras, Cornwall in Valentine and McKnight in Rhodes. Cards 3 and 11 (both "Pleasance" on the wiki) sit next to each other.

### Red Dead Wiki (CC BY-SA, MediaWiki API only)

Pages checked through `api.php?action=parse&prop=wikitext`:

| Page | Revision |
|------|----------|
| Dinosaur Bones | 476749 |
| Dreamcatchers | 471713 |
| Rock Carvings | 475188 |
| Cigarette Cards | 477810 |
| Prominent Americans Card Set | 466863 |
| Legendary Animals | 477568 |
| Legendary Channel Catfish | 477345 |
| Fishing | 471513 |
| Treasure Map | 468003 |
| Treasure Hunter Challenges | 474969 |
| Rare Weapons | 430412 |
| Duchesses and other Animals | 475531 |

- **No coordinates.** The pages have tables of text directions ("North of the 'L' in Valentine…") and one location image per page.
- **Location images.** Image metadata (`prop=imageinfo|revisions`) gives none of them a source or licence statement:
  - `RDR2 dino bone Locations.png`
  - `Rdr2_dreamcatcher.jpg`
  - `RDR2-RockCarvingLocations.png`
  - `LegendaryAnimalsMap.jpg`
  - `Red Dead Redemption 2-Legendary Fish.png`

  `Exotics locations.jpg` is marked `{{Fairuse}}`, "from the Complete Official Guide". None of these images can be used as position data.
- **Card set pages** give a per-card location in text, and are useful for naming and checking cards.

### Ruled out

- **MapGenie-derived** (confirmed from each repository's own files):
  - belcaik/rdr2-map: `THIRD_PARTY_NOTICES.md` says "RDR2 source data, tiles … come from rdr2map.com / MapGenie";
  - anan139/outlawmap-rdr2: `compile_data.py`, "Compile 100% pure Singleplayer / Story Mode dataset directly from rdr2map.com (MapGenie)";
  - patreiCH72/rdr2-interactive-map: README line 84.
- **IGN-derived:** the0neWhoKnocks/red-dead-redemption-2-map (`ATTRIBUTION.md`: markers "scraped from https://www.ign.com/maps/red-dead-redemption-2/world").
- **Game file dumps** (ymap or other extracts): none were downloaded or recommended. Extracting from game files may conflict with Rockstar's licence terms. RDOMap's `discoverables.json` appears game-derived too (see above), and Cairn already relies on the same project's data.

## Coordinate conversion

`RDOMap/assets/js/map.js` (lines 461–465, present since 2020) converts in-game world coordinates to the map:

```js
gameToMap: function (lat, lng, ...) {      // called as gameToMap(worldX, worldY)
  const lati = (0.01552 * lng + -63.6).toFixed(4);
  const long = (0.01552 * lat + 111.29).toFixed(4);
```

That is:

- `map_lat = 0.01552 × world_y − 63.6`
- `map_lng = 0.01552 × world_x + 111.29`

One map unit is about 64.4 world metres. The z coordinate (height) and h (heading) are dropped. The same file also has an older `_gameToMap`, a pixel-space variant that is not needed.

The checks above put converted card positions within about 0.3–1.3 units of the small-town reference points (Tumbleweed, Blackwater, Rhodes, Armadillo). Because towns are spread out, this cannot measure accuracy finer than about 1 unit. Fitting an affine transform from towns was not needed.

## Not established

- The exact source of RDOMap's story-mode positions. The data matches the game's map icons, but no document says so.
- Whether Z-eus's cards were recorded in story mode or RedM, and the correct positions of the 4 cards with problems.
- Whether the legendary-animal and fish icons mark spawn points or only the area the icon covers. They are most likely the map icon, which is approximate.
- Whether Cairn's legendary fish total of 13 or the wiki's 15 is the right number to track.
- `gitee.com/Aaron58/rdr2-map`, found by web search, could not be reached (the proxy refused gitee.com).
- GitHub code search (which needs authentication) was not run. Only repository search was used, so a small repository that names itself differently could have been missed.

## Recommendation

- **Fact.** Open, MapGenie-free positions exist for bones, dreamcatchers, carvings, graves, exotics, wilderness chests (RDOMap, Unlicense, same coordinate system) and cigarette cards (Z-eus, Apache-2.0, world coordinates).
- **Inference.** These are good enough to pre-fill Cairn's markers. Legendary animal and fish positions from `discoverables.json` mark the right area, not exact spots.
- **Recommendation.**
  1. Add an importer for RDOMap `singleplayer.json`: bones, dreamcatchers, carvings, and optionally graves, chests and exotics. Pin a commit and credit "jeanropke/RDOMap (Unlicense)" in `packs/rdr2/game.yaml` `sources`. Use Cairn's own names, not the wiki-copied description.
  2. Import legendary animals and fish from `discoverables.json` `sp_legendaries`, marked as approximate. Settle the 13 against 15 question first.
  3. Import Z-eus's cards with the conversion above. Credit and record Apache-2.0, and keep its licence text with the generated file or in `sources`. Map the set names to the wiki's names, drop the duplicate entries, and check the 4 problem cards in-game.
  4. For story treasure hunts, rare weapons and Strangers, no open source exists. Use the wiki's text (CC BY-SA, credited) for checklist entries and place markers in-app (edit mode) as they are found.

## Imported (2026-11-30)

`tools/import_rdr2_story_collectibles.py` imports from RDOMap `edae49df` and Z-eus `4d7b1b95`:

- **RDOMap:** bones 30, dreamcatchers 20, carvings 10, graves 9, wilderness chests 83, orchids 187 (13 species), alligator eggs 20, legendary animals 16 and legendary fish 15 (both approximate map icons). Only positions and plain names are taken. Graves are numbered, not named, because the names are story spoilers. Orchids and eggs are untracked location layers.
- **Cigarette cards:** 143 markers, converted with the formula above. A recount found **three** card numbers missing from the source, not two: Fairest Flowers & Gems of Beauty #1, Famous Gunslingers & Outlaws #1, and Flora of North America #10. Gunslingers #12 and Fauna #10 are each listed twice at different places. Each second entry is one of the missing cards, judging by where the wiki's set pages place them, so the importer moves them (`CARD_DUPLICATES`). The "Gunslingers #12" by Valentine is Gunslingers #1, Frank Heck, on a gravestone northeast of town. A player who picked it up confirmed this in December 2026. The "Fauna #10" at Caliga Hall is Flora #10, the Horse Crippler Cactus, by the northwest pier. Both then pass the wiki-note place check below. Only Fairest Flowers & Gems of Beauty #1 is left without a marker. The Apache-2.0 licence text is at `packs/rdr2/story/licenses/`.
- The legendary fish total is corrected to 15, which the data and the wiki agree on.


## Story treasure hunts (2026-12-01)

Still no open source of exact positions. RDOMap's `singleplayer.json` and `discoverables.json` have no story treasure, and the Red Dead Wiki's RDR2 interactive maps (Ambarino, Lemoyne, New Austin, New Hanover, West Elizabeth, Guarma) have no treasure layer. Sites that do have them were ruled out: MapGenie / rdr2map.com, IGN, and [GTAside](https://gtaside.com/legal), whose terms say "Any reproduction, even partial, without prior authorisation is prohibited".

What Cairn does instead (`tools/import_rdr2_treasure.py`):

- **Checklist.** The 8 hunts the wiki's "Treasure Map" page (revision 468003) lists for RDR2: Jack Hall Gang, High Stakes, Poisonous Trail, Landmarks of Riches, Le Trésor des Morts (pre-order bonus), The Elemental Trail (after the epilogue, so behind the `ep2` spoiler level), the Mended Map, and the Sketched Map. That makes 29 steps, with clues adapted from each hunt's wiki page (CC BY-SA; revisions in the generated file).
- **Approximate pins.** Each step names a place. Where RDOMap (Unlicense) has a position for that place, the step gets a pin there: an in-game label (`discoverables.json` text labels such as `landmark_face_rock`), a point of interest (`discoverable_obelisk`, `discoverable_serpent_mound`, `discoverable_hermit_woman`), or a Red Dead Online point named after the place (encounters, collector items, bounty areas, RDO treasure areas). Two anchors are averaged where both exist. That gives 21 pins, which were checked against the map labels on Rockstar's tiles. They mark the area to search, not the spot. The category is untracked, so progress is counted once, in the checklist.
- **No pin** (no named position in RDOMap): Tiny Church, Mysterious Hill Home, Limpany, the Saint Denis docks passage and graveyard, Manito Glade, Reed Cottage, and the High Stakes random encounter, which roams between Diablo Ridge and Riggs Station.

## Marker descriptions (2026-12-01)

`tools/import_rdr2_story_notes.py` adds `notes` to markers where a source gives per-item text that can be tied to the right marker:

| Category | Source | How matched | Result |
|----------|--------|-------------|--------|
| Orchids (187) | RDOMap `langs/en.json` `map.singleplayer.sp_orchid_<species>.desc` (Unlicense) | species in the marker id | all 187 |
| Legendary animals (16) | Red Dead Wiki "Legendary Animals", RDR2 table (CC BY-SA, revision 477568): name, area, and an unlock condition when it is a challenge (story unlock missions are left out as spoilers) | animal type | all 16 |
| Legendary fish (15) | Wiki "Fishing" species table (bait) and each "Legendary <fish>" page's infobox `loc` | species | all 15 |
| Rock carvings (10) | Wiki "Rock Carvings" table (revision 475188) | number | all 10 |
| Dinosaur bones (30) | Wiki "Dinosaur Bones" (revision 476749) | explicit table in the tool (`BONES`), checked on the map | all 30 |
| Dreamcatchers (20) | Wiki "Dreamcatchers" (revision 471713) | explicit table in the tool (`DREAMCATCHERS`), checked on the map | all 20 |
| Graves (9) | Wiki "Paying Respects" (revision 475145), locations only | RDOMap's grave keys end in the character's initials (`sp_grave_hm`, ...), matched to the wiki's list by name; every one fits its location on the map | all 9, no names |
| Cigarette cards (143) | The wiki's 12 "... Card Set" pages | card number and place must agree (below) | 130 |

The matching was tested by placing each wiki entry at the places its clue links to (RDOMap and settlement positions) and finding the nearest marker. For rock carvings the wiki's numbering agrees with RDOMap's at every carving whose clue names a specific place (1, 3, 5, 7, 8 and 10; carving 4's only anchor is the Dakota River and carving 6's is Strawberry, both too coarse to test). For dinosaur bones and dreamcatchers the numbering differs (for example wiki dreamcatcher 1 is RDOMap's 3), and a nearest-place match was ambiguous for several. They were matched by hand instead. Each marker was drawn on Rockstar's map tiles, and its clue was read against the map lettering it cites. For example, wiki dreamcatcher 12 ("between the second N and the E of Annesburg's lettering, just above") is RDOMap's 17, which sits exactly there; wiki bone New Austin 7 ("slightly west of the G of Ridge") is RDOMap's 29. Bones were first grouped by state (the wiki's sections and RDOMap's area names split the same way: 5, 2, 12, 3 and 8), then matched within each group. The two bones north-west of Valentine (RDOMap 06 and 23, about 3 units apart) were told apart by the river: the Ambarino clue says the north side of the Dakota River, and 06 is north of it while 23 is on the bank. The tool refuses to run if the wiki rows stop covering the markers one to one.

**Cigarette cards.** Z-eus's data gives each card's set and number but not its name. Each wiki set page lists its 12 cards with the place each is found ("Steam Locomotive 1814 … Abandoned Church, Lemoyne: … a bird's nest"). The rows run in card-number order: across all 12 sets, about 120 rows land on the card with the same number at the place the row names. So a card gets the row's text only when both agree: row *k* is card #*k*, and card #*k* lies within 6.5 map units of the named place (9 for large towns), using RDOMap and settlement positions. 130 of the 143 cards pass. The 13 that don't name a place with no open position (Braithwaite Manor, Vetter's Echo, Huron Glen, Clawson's Rest, Fairvale Shanty, Southfield Flats, Robard Farm), or sit too far from the named place to be sure (for example Breeds of Horses #8, whose row says Fort Wallace). They are left without notes. The two duplicate entries, now moved to Gunslingers #1 and Flora #10, get notes.

Category descriptions in `mode.yaml` for dinosaur bones and wilderness chests come from RDOMap's `langs/en.json` (Unlicense). Alligator eggs have no per-item text in any source (they are interchangeable nest spots, and RDOMap's description is empty), so they get a category description adapted from the wiki's "Duchesses and other Animals" page (revision 475531): Algernon's third request asks for 25 gator eggs.

Wiki pages are fetched with a plain `User-Agent: Cairn pack importer` header, because Fandom answers 403 to Python's default one.

**Graves.** Who is buried where is a story spoiler, so names are used only inside the tool to match, and are never written to the pack. Each note keeps only the wiki's location sentences: any sentence that mentions a character name is dropped, and the two graves that lie together in Bluewater Marsh get "Two graves lie together here; visit both." instead. The story missions that unlock each grave are left out too, and grave markers have no wiki link, because the wiki page names everyone.

**Towns, fast travel and wild flowers.** Story settlements and Online fast travel points get the town's type, region and state from the infobox of its wiki page ("City in Bayou Nwa, Lemoyne."). The wiki's "Fast Travel" page (Red Dead Online section) names the two posts Online adds to Story mode's stagecoach stops (Lagras and Manzanita Post), and says the fare depends on distance. Online wild flowers get their species description from the wiki's "American Wild Flowers" table, placed before the Collectors Map's own night-only, bush and tool notes.

**Still without per-item notes:** alligator eggs and wilderness chests (interchangeable spots with no per-item text in any source; both have a category description instead).

**The last 13 cigarette cards.** These failed the automatic rule because their place has no open position (Braithwaite Manor, Vetter's Echo, Huron Glen, Clawson's Rest, Fairvale Shanty, Southfield Flats, Robard Farm, Old Trail Rise) or because their anchor was wrong (Fort Wallace). So each was checked by hand: the card was drawn on Rockstar's map tiles and compared with where that place's own wiki page puts it. Examples: Robard Farm is "within the Southfield Flats, north of the larger lake", which is where Stars of the Stage #1 sits. Vetter's Echo "lies southwest of Hanging Dog Ranch", and both of its cards are there, at (-56.2, 74.5) against the ranch's (-51.6, 78.5). Huron Glen is "roughly due west of the Van Horn Trading Post". Twelve fit and are listed in `CHECKED_CARDS`. Famous Gunslingers #10's row names "Fort Wallace & Bluewater Marsh", and the card is in Bluewater Marsh. One does not fit: Breeds of Horses #8, which the wiki puts at Fort Wallace while the card's position is in Grizzlies East, about 21 units away. It keeps the wiki text with a warning to check in-game (`DOUBTFUL_CARDS`). All 143 card markers now have notes; the three cards missing from the source data (Famous Gunslingers #1, Flora #10, Gems of Beauty #1) have no marker.
