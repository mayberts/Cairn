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
  (3566821), plus the 90 book and 14 mask pages. The quest pages were added on 2026-12-09; each
  quest file's header names its index page's revision.

What was taken:

| Checklist | Source | Notes |
| --- | --- | --- |
| Skill books | Skyrim:Skill Books lists the 90 books (`{{Book Normal|...}}`); each book page's `{{Game Book}}` gives `skill=` and `loc=` | One section per skill (18 × 5). Notes list every copy's place; `{{Map Link}}` coordinates are dropped. |
| Dragon Priest masks | Skyrim:Armor Artifacts, "Dragon Priest Masks" | 10 base game (with Konahrik) and 4 Dragonborn. Notes are the first sentence of the mask's page, which says where it is. |
| Stones of Barenziah | Skyrim:No Stone Unturned, the locations table | The 24 Unusual Gems: place, hold, how to reach it, the related quest and whether it counts as stolen. |
| Word walls | Skyrim:Dragon Shouts lists the shouts (`{{Shout Entry}}`); each shout's `{{Shout Summary}}` gives `location1-3` and `word1-3`; each wall's place page, `{{Place Summary}}` `region=` and `location=` | 54 walls, one section per hold (Ironbind Barrow's page gives none: Winterhold). Words taught elsewhere (the Greybeards, Paarthurnax, Odahviing, Hermaeus Mora, Durnehviir, Dragonrend's Elder Scroll) are left out. Notes: the shout and word, the place's directions, and whether a quest opens it. |
| Standing Stones | Skyrim:Standing Stones (the table) and Skyrim:All-Maker Stones | The 13 Standing Stones and the 6 All-Maker Stones (Dragonborn), with UESP's directions. |
| Dragon claws | Skyrim:Quest Items (the Dragon Claws table) | The 10 claws and the Amethyst Claw's two halves (Dragonborn), with form ids (ticked when an inventory holds one), where each is, its door's combination and quest. Pinned at the dungeon or person that has it: the Golden Claw at Bleak Falls Barrow (Arvel), the Sapphire at Ivarstead (Wilhelm), the Amethyst halves in Vahlok's Tomb (from Lost Legacy). |
| Daedric artifacts | Skyrim:Daedric Quests (the quests table's Reward column) and each reward's page | The rewards whose page says `artifacttype=Daedric Artifact` (18; the Rueful Axe, gold and a follower are left out), with the Prince, quest and level, and form ids (ticked when an inventory holds one; the Oghma Infinium also once read, the Skeleton Key once Blindsighted is done). Pinned by hand where the quest hands each over (from the quest pages): the shrines, Haemar's Shame, Septimus Signus's Outpost, Bloated Man's Grotto, Largashbur, Kilkreath Ruins, Reachcliff Cave, Morvunskar (the portal to Misty Grove), Nightcaller Temple and Irkngthand; in Winterhold (the Black Star), Falkreath (the Ring of Hircine), Whiterun, Markarth and Solitude. The Shrine to Peryite's place page gives game coordinates, fitted like the skill books'. |
| Black Books | Skyrim:Black Book (book) (the compilation) and each book's page | Dragonborn's 7 Black Books, with where each is, its quest and its form id (ticked when an inventory holds one or the save marks it read). Pinned on the Solstheim sketch beside the place's other pins: the Temple of Miraak, Nchardak, Benkongerike, Raven Rock Mine, White Ridge Barrow, Kolbjorn Barrow and Tel Mithryn. |
| Elder Scrolls | Skyrim:Elder Scroll (a section per scroll, with its Item Data row) | The 3 scrolls (Dragon; Sun and Blood from Dawnguard) with the first paragraph of each section and form ids (ticked when an inventory holds one, or once the quest that brings it is done, as scrolls can be sold: Discerning the Transmundane, Awakening, Beyond Death). Pinned at the Tower of Mzark's lift (Blackreach is underground), Dimhollow Crypt (Serana carries the Sun scroll) and Castle Volkihar, whose courtyard portal leads to the Soul Cairn. |
| Aetherium Shards | Skyrim:Lost to the Ages (its walkthrough sections The Tonal Lock, The Aetherium Site, Mine and Storage, and the Quest Header's rewards) | The 4 shards, each with where it is from its section, and the Aetherium Forge with the three Aetherial items it can make. Arkngthamz's shard ticks at DLC1LD stage 126; the save names no stage for the other three one by one (150 is all four), so they tick by hand or with the forge (stage 225), which implies all four. Pinned beside the Dwarven ruin pins for Arkngthamz, Deep Folk Crossing, Raldbthar, Mzulft (the Dwarven Storeroom is a few feet south) and the Ruins of Bthalft. |
| Houses | Skyrim:Houses (the City Houses table, and a section per house under City, Hearthfire and Dragonborn Houses) | The 9 houses you can own without Creation Club content: each note is its section's first sentence and the ones on how to get it (who sells it, what makes it available), plus a city house's price and housecarl from the table. No save fact, so they're ticked by hand. City houses are pinned by their city; the three Hearthfire plots at places estimated from their page's directions (Heljarchen Hall north of Loreius Farm, Lakeview Manor south of Lake Ilinalta, Windstad Manor between the Abandoned Shack and High Gate Ruins); Severin Manor in Raven Rock on the Solstheim sketch. |
| Orc strongholds, giant camps | Skyrim:Orc Strongholds and Skyrim:Giant Camps (lists of `{{Place Link}}`, read like Skyrim:Dwarven Ruins), and each place's `{{Place Summary}}` `region=` and `location=` | 4 strongholds and 12 camps, one section per hold. The strongholds' pages give no `location=`, so their `description=` stands in. Pinned at places estimated from those directions, except Tumble Arch Pass, whose page has a Map Link (game coordinates), and Largashbur and Mor Khazgur, already placed for other pins. |
| Dragon lairs | Skyrim:Dragon Lairs (a `{{Place Link}}` list, read like the others) and each place's `{{Place Summary}}` | The 11 lairs by hold (Saering's Watch on Solstheim). Every lair has a word wall, so each pin sits beside that wall's pin. |
| Nordic ruins | Skyrim:Nordic Ruins (a `{{Place Link}}` list, read like the others) and each place's `{{Place Summary}}` | The 46 ruins by hold (5 on Solstheim); "(place)" is dropped from a name (Bleak Falls Barrow). 32 are places already pinned for something else (word walls, masks, books), so the ruin's pin sits just below; the other 9 on the mainland are placed from their pages' directions, and Solstheim's beside the sketch's barrows (Gyldenhul Barrow on Horker Island). |
| Forts | Skyrim:Military Forts (a `{{Place Link}}` list, read like the others; Castle Volkihar's courtyard and keep are listed one level in, so they go in its notes) and each place's `{{Place Summary}}` | The 32 places with the fort map marker by hold (3 on Solstheim). 6 are places already pinned, so the fort's pin sits just below; 23 mainland places are estimated from their pages' directions (Northwatch Keep as for its Nirnroot); Solstheim's are placed around Fort Frostmoth on the sketch. |
| Mines | Skyrim:Mines (a `{{Place Link}}` list, read like the others) and each place's `{{Place Summary}}` | The 26 mines by hold (3 on Solstheim). A location that is just a settlement's name reads "In Darkwater Crossing"; one with none uses the description ("A small iron mine in eastern Dawnstar"). Pinned from those directions, a town's mine by the town as Bart draws it; Dushnikh, Gloombound and Mor Khazgur Mines beside their strongholds, Fort Fellhammer below its fort pin. |
| Military camps | Skyrim:Military Camps, only the part inside `<onlyinclude>` (the two unused camps after it are left out), and each camp's `{{Place Summary}}` | The 19 Imperial and Stormcloak camps of the civil war, by hold; each exists only while its side holds no fort there (see the page's notes). Pinned from their pages' directions and the places those name. |
| Ships and shipwrecks | Skyrim:Ships (redirected from Shipwrecks) and each page's `{{Place Summary}}` | The 15 ships and wrecks by hold, Creation Club's Dead Man's Dread included as UESP lists it. Pinned from their directions; the Brinehammer and Icerunner as for their Nirnroot clusters, and the Winter War by hand, as its Map Link lands far out to sea (the fit is weakest at the map's eastern edge). |
| Docks and lighthouses | Skyrim:Other Places, only its Docks and Lighthouses sections (`PLACE_SECTIONS`; the cellars and the Arcanaeum are interiors), and each page's `{{Place Summary}}` | 4 docks and 2 lighthouses by hold. Riften Docks' page redirects to a Creation Club house that is reached from them; its region and location still describe the docks. |
| Quest starts | Each quest's page: its `{{Quest Header}}`'s `Giver` and `Loc` | Where 248 of the 258 quests are picked up: the giver's place where UESP names one (Brynjolf and Delvin in Riften's Ragged Flagon, Isran at Fort Dawnguard, Neloth at Tel Mithryn), otherwise the first place `Loc` lists, judged by hand in `QUEST_STARTS`. The ten that start anywhere or outside the map (Sovngarde, the Soul Cairn, Apocrypha, any tavern, the first Unusual Gem) have no pin. A few places quests need were added by their place pages' directions (`QUEST_PLACE`; Anga's Mill from its Map Link). Pins at one place fan out in rings. |
| Daedric shrines, towers and camps | Skyrim:Daedric Shrines, Skyrim:Towers and Skyrim:Camps (bandit and Forsworn camps; military and giant camps have their own lists), and each place's page | 10 shrines, 20 towers and 10 camps by hold, with each Place Summary's `location`. Two pages give no hold (Last Vigil says `None`; the Shrine of Nocturnal is the Ragged Flagon's cistern), so `PLACE_REGION` puts them in the Rift, where their text does. Pinned by hand from their directions and their neighbours' pages; the Abandoned House and the Shrine of Nocturnal sit on Markarth's and Riften's crests, Giant's Grove at Fallowstone Cave, and Bujold's Retreat and Haknir's Shoal on the Solstheim sketch. |
| Caves | Skyrim:Caves and each cave's page | The 92 caves by hold, with each Place Summary's `location` (Nightingale Hall's page gives no hold, so `PLACE_REGION` puts it in the Rift). Blackbone Isle Grotto and Red Scar Cavern come with Creation Club content, but UESP's list carries them like the Dead Man's Dread among the ships, so they're kept. Pinned by hand from their directions and their neighbours' pages (`CAVES`); caves other lists already pin (Movarth's Lair, Red Eagle Redoubt, Clearspring Cave) keep that place. Darkfall Passage is in the Forgotten Vale and has no pin. |
| Landmarks | Skyrim:Landmarks (general landmarks, clearings, groves and passes) and each place's page | The 40 landmarks by hold, with each Place Summary's `location` (one name in the list carries a stray left-to-right mark, which the importer strips). Some are also on other lists (Giant's Grove, Brittleshin Pass, Cold Rock Pass); those keep the same pin place. Pinned by hand from their directions (`LANDMARKS`); the Druadach, Jerall and Velothi Mountains at their labels on the map, Ancestor Glade where Moss Mother Cavern leads into it, and ten on the Solstheim sketch. |
| Settlements | Skyrim:Settlements (its Towns, Minor Settlements, Farms, Wheat Mills, Wood Mills and Shacks sections; its Orc strongholds and Hearthfire estates are on their own lists) and each place's page | The 72 places by hold, with each Place Summary's `location` (or its description where it gives none). Pinned by hand from their directions (`SETTLEMENTS`); the towns at their icons on the map (Rorikstead and Shor's Stone read off it), places others lists already pin at the same spot, and seven on the Solstheim sketch. Japhet's Folly is its own worldspace and has no pin. |
| Shrines of the Divines | Skyrim:Shrines (a `===place===` under each `==Shrine of <Divine>==`) | The 61 shrines, a section per Divine (Akatosh to Zenithar, Talos and Dawnguard's Auriel), each with the first two sentences of its description. 27 give game coordinates (`{{Map Link|x=|y=}}`), pinned through `game_to_map`; the rest are inside a temple, Hall of the Dead, fort or dungeon, so they go at that place (`SHRINE_AT`, fanned out where several share one), and the two on Solstheim (whose coordinates are on Dragonborn's map) are placed by hand on the sketch. The Inner Sanctum's is in the Forgotten Vale and has no pin. |
| Dragon mounds | Skyrim:Dragon Mounds (the Locations table) | The 24 mounds by hold, each with the table's note on when it opens. 22 give game coordinates, pinned through `game_to_map`; the two on Solstheim (UESP leaves their coordinates blank) are placed by hand from their names (Frozen Shoals by Horker Island, Temple Foothills by the Temple of Miraak). |
| Inns and stables | Skyrim:Inns (its table, not the "Other" taverns the game doesn't count as inns) and Skyrim:Stables (a place list, read like the other place lists) | The 18 inns by hold, with where each is, its innkeeper and the table's details; the 6 stables (Katla's Farm is Solitude's). Pinned by hand: a town's inn just off its town, the roadside Nightgate and Old Hroldan inns as in the settlements list, each stable outside its city's gate. |
| Unique weapons and armour | Skyrim:Unique Weapons and Skyrim:Unique Armor (their `===` headings), and each item's page | The 91 items under each list's sections, Creation Club ones (`{{CC`) left out. Notes are the first three sentences of the page's first paragraph after its `{{Artifact Summary}}`. Ticked from a save by having the item (`has:` its form id), except the 8 whose fact another list already ticks (Dragon Priest masks, Daedric artifacts, quest rewards), which are ticked by hand. Pins are judged from each page's prose and the place pages' directions (`UNIQUE`, `UNIQUE_PLACE` in `tools/skyrim_pins.py`); the arrows, Karliah's Bow, General Tullius' Armor, Ulfric's Bracers, the Dragon Priest Dagger and the Woodsman's Friend have no single place and no pin. Pieces at one place fan out in rings. |
| Treasure maps | Skyrim:Treasure Maps (the table) and each map's page | The 13 maps (Deathbrand's from Dragonborn): where each map is (the page's `loc`, or the table's map column), the area its chest is in, and the page's Explicit Instructions. Opening a chest isn't something a save shows, so they're ticked by hand. Pinned at the chest's area; Deathbrand's at Haknir's Shoal on the Solstheim sketch, as its chests are spread across the island. |
| Stalhrim deposits | Skyrim:Stalhrim (the Mineral Sources table) | The 7 places with stalhrim deposits (19 in all), all on Solstheim, with UESP's details. Deposits regrow, so they're a map layer that isn't counted. Placed by hand on the Solstheim sketch from the places' UESP directions (Stalhrim Source east of Broken Tusk Mine; the unnamed island northeast of Northshore Landing, which the sketch doesn't draw). |
| Shadowmarks | Skyrim:Shadowmarks (Thieves Guild) | Each mark UESP lists, by city and mark (Creation Club ones left out): Whiterun's and Riften's numbered marks, with their spots on UESP's city maps (pixel positions from the page's `{{Image Mark}}` templates; the map images themselves aren't used), those off the map, and the Other Places table. Nothing in a save records them. Pinned around the city's crest on Bart's map: the mapped ones keep their layout at half a map unit a pixel, the rest fan out beyond them. |
| Crimson Nirnroot | Skyrim:Crimson Nirnroot (the Plants list) | Blackreach's 44 plants, a section per landmark, one entry per plant. Blackreach has no free map (UESP's are built from game images), and the page places plants only by landmark, so they have no pins. |
| Dwarven ruins | Skyrim:Dwarven Ruins (the list) and each ruin's Place Summary | The 22 ruins by hold, with UESP's directions; the places listed within one (Blackreach's halls) go in its notes. |
| Quests (11 checklists) | The quest line index pages (Skyrim:Main Quest, Companions, College of Winterhold, Thieves Guild, Dark Brotherhood, Imperial Legion, Stormcloaks, Daedric Quests, Side Quests, Dawnguard Quests, Dragonborn Quests); each quest page's `{{Quest Header}}` (`ID=`, `description=`) and `{{Journal Entries}}` | 258 quests, the index page's sections kept. Radiant and miscellaneous quests are left out; a quest listed under two lines stays in its own one (Delayed Burial under the Dark Brotherhood, the Dawnguard and Dragonborn side quests under their add-on). Notes are the one-line description. |

Each page also carries the game's form IDs (book `id=`, mask `objectid=`, stone RefIDs), kept in
UESP's pages for a later save-file link; the checklists don't store them yet.

## Steam achievements (used)

- Special Edition (app 489830) has 75 achievements. Steam's schema, which pairs API names with
  display names, needs a Web API key, and its public stats page redirects away. The keyless
  `ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid=489830` gives the API names
  with each one's share of players: `NEW_ACHIEVEMENT_1_0` to `NEW_ACHIEVEMENT_75_0`.
- Names and descriptions come from UESP's Skyrim:Achievements (CC BY-SA 2.5), whose tables list
  them in the game's order: the base game's 50 (its PlayStation-only Platinum row left out), then
  Dawnguard, Hearthfire and Dragonborn. The n-th row is taken as `NEW_ACHIEVEMENT_<n>_0`.
- Checked 2026-12-09 against the global percentages: along every chain a later step is rarer
  (the main quest 72.2, 49.6, 37.1, 21.9, 18.2, 15.4, 13.0, 12.5%; levels 5/10/25/50 at 52.2,
  42.8, 28.4, 12.6%; Blessed 62.1% before Standing Stones 9.1%; Daedric Influence 29.8% before
  Oblivion Walker 3.4%; Landowner 17.1% before Land Baron 4.9%; each add-on's quest line falling
  the same way). An order off by even one place would break those chains.
- Item ids are the API names slugged, as `tools/import_steam_achievements.py` makes them, so an
  import from Steam's schema later would keep the same item keys. An achievement whose UESP
  description is exactly "Complete <quest>" implies that quest's entry (21 of them).

## Not used

- Maps: UESP's map tiles (`maps.uesp.net`) and the official map (`File:SR-map-Skyrim.jpg`,
  `{{esimage}}`) are game artwork with no reuse licence. The hold maps are `{{uespimage}}`.
- `File:SR-map-Roadmap.png` (Petrushka, public domain) was used briefly; the owner preferred the
  parchment map below.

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
  rivers. Good for "roughly here", like RDR2's treasure pins. Word walls and Standing Stones are
  placed the same way (added 2026-12-09).
- Skill book copies (added 2026-12-09). UESP's book pages give game coordinates
  (`{{Map Link|x=|y=}}`) for 140 of the 476 copies, the ones out in the open. 15 places with a hand
  position also have game coordinates, from copies at them or "N ft <direction> of" them (a foot is
  about 21.33 units). A least-squares affine fit over those 15 misses them by 100-300 map units
  (Bart's map is drawn, not surveyed), so `game_to_map` bends the fit towards each anchor by
  inverse-distance weights: a copy at a place lands on that place's other pins. The fit also showed
  the Autumnwatch Tower word wall placed west of Arcwind Point when it is east, so it moved. Copies
  in a city go on its crest, and copies at a place with a hand position go on that place, fanned out
  in a spiral. The rest (most dungeons, Blackreach, Apocrypha, a copy someone carries) get no pin:
  267 pins cover 89 books (263 before the Dwarven ruins gave more places a position), and Orsinium and the Orcs, all of whose copies are in unplaced dungeons,
  has none. Each pin has `item:` naming its book, so any copy ticks the book.
- Bart's map marks places with small red crosses, and several sit where UESP puts a Standing
  Stone (the Apprentice Stone in the marsh, the Lady Stone on its island, the Guardian Stones by
  Riverwood, the Lord, Ritual, Atronach, Shadow and Tower Stones), so those pins sit on them.
- Dwarven ruins (added 2026-12-09) are placed the same way. Four sit on red crosses that match
  UESP's directions (Irkngthand, Alftand, Bthardamz, Kagrenzel), and the Great Lift at Mzinchaleft
  comes from a skill book copy's game coordinates through `game_to_map`. Tower of Mzark is pinned
  at its lift up from Blackreach, and Nchuand-Zel on Markarth, under which it lies. Blackreach
  itself, a cavern under three ruins, has no pin. Solstheim's three ruins are on the Solstheim map.
- Nirnroot (added 2026-12-09). UESP's Skyrim:Nirnroot names the 19 places with 3 or more plants
  (78 of the 166 plants, in 19 of 85 places); its map of every plant
  (`SR-Skyrim-Map-Nirnroot.png`) is built from the game's map, so not usable. The clusters are
  pinned as a map layer that isn't counted (Nirnroot regrows), from skill book copies' game
  coordinates where one is near, else from UESP's directions. In far-west Haafingar the fit put
  pins off the coast, so Mor Khazgur became an anchor, and the Northwatch Keep, Rimerock and Mor
  Khazgur clusters are placed by hand.
- The 4 Dragonborn masks are on Solstheim, off Bart's map. They are pinned on the Solstheim map
  below, at the barrow, sanctum, temple and mine each mask's page names; Solstheim's word walls and
  All-Maker Stones are placed from UESP's directions relative to the places that map draws. The
  word walls in Apocrypha and the Forgotten Vale (other realms) have no pin.

## Solstheim map (drawn for Cairn)

- No free map of Solstheim was found. UESP's Solstheim maps (`User-Roger-Solstheim Map*.jpg`) are
  tagged `{{uespimage}}`: built from Bethesda's game images, so not usable here. Bart drew no
  Solstheim map, and Wikimedia Commons has none.
- `tools/skyrim_map/solstheim.py` draws a schematic one in Bart's colours and lettering. Places are
  set from the `location` field of UESP's Place Summaries ("Southeast of Raven Rock / Northwest of
  Hrodulf's House"); the coastline, trees and peaks are invented and only suggest the snowy north
  and the ash-covered south. The output takes CC BY-SA 2.5 like the UESP text it draws on.

## Save files

Read by `cairn/saves.py` (format `skyrim`), from UESP's pages on the format (Skyrim Mod:Save File
Format, ChangeFlags, REFR Changeform; CC BY-SA 2.5, checked December 2026):

- A save (`.ess`) starts with `TESV_SAVEGAME` and a header (version 12 for Special Edition, 9 or
  older for Legendary). SE saves compress the body after the screenshot with LZ4 (block format,
  `compressionType` 2; read with the `lz4` package, BSD licence). A change form's own data may also
  be zlib-compressed (when its second length is non-zero).
- The body lists plugins (and light plugins from form version 78), then a table of offsets, global
  data, the change forms and the form id array. The offsets count from a point before the body, so
  the reader works out the gap from where the first global data table really is.
- Forms appear as 3-byte RefIDs: type 1 is a Skyrim.esm form id, type 0 an index into the form id
  array, whose top byte is a slot in the save's plugin list. Facts use the official masters' usual
  slots (00 Skyrim, 01 Update, 02 Dawnguard, 03 HearthFires, 04 Dragonborn), as UESP writes ids, so
  the pack doesn't depend on the player's load order. Mods' forms are left out.
- **Skill books:** a BOOK change form with CHANGE_BOOK_READ (`0x40`) or CHANGE_BOOK_TEACHES (`0x20`,
  set once a skill book has raised its skill) is `read:<book>`. Two books have a second copy with
  its own id; either counts.
- **Stones of Barenziah:** all 24 are one item (Unusual Gem, `0009DFBB`), so the count carried
  can't say which. Each stone is its own placed reference (UESP's table on No Stone Unturned gives
  the RefIDs), and a reference that's been picked up keeps a change form with CHANGE_FORM_FLAGS
  (deleted or disabled) or CHANGE_REFR_CELL_CHANGED (moved into a container): `taken:<reference>`.
  It stays after the stones go to Vex. Not yet checked against a real save; one risk is a stone
  a quest or house upgrade moves (Proudspire Manor's) ticking early.
- **Dragon Priest masks:** `has:<armor>` when any inventory change form (the player's, a
  container's, a mannequin's) holds a positive count of the mask. UESP's notes on the data before
  an inventory (extra data) are incomplete, so rather than walk it the reader looks for the mask's
  RefID followed by a count from 1 to 1,000,000. A mask taken out of its first container shows
  there as -1, which doesn't count. Miraak has six levelled versions; any counts. Not yet checked
  against a real save.
- **Quests:** a QUST change form (type 8) with CHANGE_QUEST_STAGES (`0x80000000`) lists the
  quest's stages, each a stage number and a done flag, after the fields its other change flags add
  (`0x1` 6 bytes, `0x2` 2, `0x4` 4; the count is a vsval). The form doesn't name the quest, and UESP
  gives editor ids, not form ids. But a save keeps the Papyrus state of each quest's stage
  fragment script, named by the Creation Kit `QF_<EditorID>_<FormID>`; the reader matches those
  names to the change forms on the low 24 bits of the form id (an add-on's own scripts number its
  file 02, whatever its slot). Each done stage is `quest:<EDITORID>:<stage>`, and a quest ticks on
  any stage its UESP journal table marks `fin`. A quest with no stage script, or one the player
  has never touched, has nothing to read. Not yet checked against a real save.
- `tools/skyrim_save_check.py` prints, for a real save, what it holds for each mask, stone and
  quest.
