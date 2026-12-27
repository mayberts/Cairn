# Red Dead Redemption 2 (PC) save format

Checked 2026-12-01 against the owner's own PC saves: a 25.4% autosave after "Pouring Forth Oil IV" (February 2020) and an 84% autosave after "American Venom", the last story mission (July 2021). Both have a copy, and each copy reads the same. Read by `cairn/saves.py` (format `rdr2`).

## Sources

- **The owner's saves.** Everything below was confirmed on them.
- **Dxian998/RDR-Save-Crypto** (MIT). This says the file is a 0x110-byte header and an AES-256-ECB body, with no extra rounds. Cairn's reader is written separately with `cryptography`, and no code was copied. Like RDR1, the key is built into the game. Cairn takes it from `CAIRN_RDR2_SAVE_KEY` and never ships it.
- **definitelynotcrab/rdr2_asl**, a LiveSplit autosplitter that has no licence. Its table of mission ids and names was used as a lead. Each id was then hashed and looked up in the owner's saves. Only the facts (which id is which mission) are used, and they are written out in `tools/import_rdr2_missions.py`. None of its code or wording is used.
- **femga/rdr3_discoveries** (no licence). Its game asset names were hashed to find the names `bone_NN` and `wilderness_chest_NN` (below). Nothing from it is used in Cairn.
- **jeanropke/RDOMap and RDR2CollectorsMap** (Unlicense). Their item names were hashed the same way. They use their own names, not the game's, so nothing matched.
- **creativewild/rdr2-scripts-decompiled** (the game's own scripts, decompiled; no licence). Read only for the names they use (`bone_00`, `rock_04_bgv`, `orchid_cigar_03`, card set order), which were then checked against the saves. None of it is copied into Cairn.
- **Halen84/RDR3-Decompiled-Scripts** (the game's own scripts, decompiled, game build 1491.50; no licence). Read only for legendary fish in `fishing_core.c`: their numbering, and when a catch enters the compendium. Only the facts are kept (the species-to-number pairs in `LEGENDARY_FISH_NUMBERS`); none of its code is copied into Cairn.
- **Cigarette card names:** see "Cigarette cards in the inventory" below.

## Layout

| Offset | Size | Meaning |
|--------|------|---------|
| 0 | u32 (big-endian) | 4 |
| 4 | … | UTF-16LE title, e.g. `(Autosave) American Venom (84.0%) - 07/17/21 22:47:38` |
| 0x110 | … | Body: AES-256-ECB, a single pass, always whole 16-byte blocks |

The decrypted body begins `RSAV`, followed by little-endian u32 fields: version (3), header size (0xB0), total size and chunk count (9). Then come 16-byte chunk entries (`tag hash, 0, offset, size`) for `S000` to `S008`. A wrong key fails cleanly, because the body will not start with `RSAV`.

The section `CODE` sits at the header size, before `S000`. It is a 16-byte name, then the parts `PSIN`, `PMAP`, `PSCH`, `PSIG` and `CHKS`. Each part starts with a 4-byte tag and a big-endian u32 length that includes the tag. This is Rockstar's PSO format: big-endian throughout, with names stored as Jenkins one-at-a-time hashes.

- **`PSCH`** is the schema. The u32 at +8 is a count, followed by `(name hash, offset)` pairs. Each structure is `u32 count, u32 size, u32 0`, then `count` 12-byte fields: `u32 name hash, u8 type, u8 subtype, u16 offset, u32 ref`. Enums are stored here too (with a flag in the top byte of the count, and 16-byte entries), so they are told apart by size. Field names are hashed case-sensitively (`foundCount`). Item names inside the data are hashed lower case.
- **`PMAP`** lists the data blocks. It has a u16 count at +16, then 16-byte entries from +24: `struct hash, offset into PSIN, 0, length`.
- **`PSIN`** holds the data.
- **Arrays** (field type 13) are a pointer and a count. The pointer's low 12 bits are a block number (counting from 1) and its high bits are an offset. A u16 count follows 8 bytes later. The array's `ref` gives the index of the field that describes one item.

## Missions (used)

The `CODE` section has a struct with a `missions` array field. Each item is 12 bytes: `u32 mission id hash, u32 state, u32 time`.

- **The id** is the hash of the game's own mission id, lower case: `wnt1` is Outlaws from the West, `fin2` is American Venom. Story missions use three letters and a number (`mud3`, `gry1`). Strangers and side missions start with `r` (`rabi1`, `rstr31`).
- **The state** is the game's enum (its value names hash to these words): 0 `INCOMPLETE`, 1 `SKIPPED`, 2 `COMPLETE`, 3 `BRONZE`, 4 `SILVER`, 5 `GOLD`. Story missions finish with a medal (3–5). Stranger missions without medals finish as 2. Cairn counts 2 and above as done.
- **The list grows in the order missions are finished.** The 25.4% save has 34 items. The 84% save has 172, and its first 34 are the same ones in the same order.

**Mapping to the checklist: all 123 story missions.** The game's text uses each mission id as the label of its title. In the public text dump, the hash of `wnt1` is the label for "Outlaws from the West", `bou1` for "Good, Honest, Snake Oil" and `rabi22` for "The Best of Women". So every id is named by the game itself, and `SAVE_IDS` in `tools/import_rdr2_missions.py` was checked id by id against those titles.

- **Ids:** they first came from an autosplitter table (definitelynotcrab/rdr2_asl, no licence, facts only). The game's titles corrected three of its entries: `bou1` is "Good, Honest, Snake Oil", not a bounty; "We Loved Once and True III" is `mry1`; "Money Lending and Other Sins VII" is `rstr33`.
- **Missions in parts:** where the game splits a checklist mission into parts, the last part is linked. "Fatherhood and Other Dreams" is `rmary3` then `mry3`, and "Advertising, the New American Art" is `rbrt0` then `brt1`.
- **In the owner's finished save:** every linked id except "Of Men and Angels" I and II (`rcld21`/`rcld22`, optional and not played; their titles match).

## Stranger missions (used)

`packs/rdr2/story/checklists/strangers.yaml` lists the wiki's 26 Stranger strands one entry per part (85 entries), linked to the game's ids (`STRANGER_IDS` in `tools/import_rdr2_missions.py`). 82 are linked.

- **Checked:** the owner's before/after saves around one Stranger mission, titled "He's British, of Course", added exactly one mission, `rktty1`, as the table says. Every Stranger id in the finished save fits the table. 33 of the linked parts are in that save.
- **Checked against the game's titles** ("The Ties That Bind Us - III" and so on). These show more parts than the wiki lists: "The Noblest of Men, and a Woman" has four (`rcal11`, `rcal1b`, `rcal12`, `rcal13`) besides its four gunslingers, "The Ties That Bind Us" five (`rbwcg1`, `3`, `4`, `6`, `7`; `2` and `5` are earlier stages of II and IV), and "A Bright Bouncing Boy" three. The checklist has those parts. "To the Ends of the Earth" is `rehec2`.
- **Not linked:** the three Charlotte Balfour entries. They are companion activities and have no mission ids.

## Collectables (used)

Also in `CODE` is a struct with three arrays. Their item structs share a `key` field, the hash of the collectable's name:

| Array | Item | Contents |
|-------|------|----------|
| `uniquefindAndKeepItems` | `key`, `found` (u8) | 106: `treasure_hunt_loot_01`–`_24`, then `wilderness_chest_01`–`_82` (the chests' `found` is never set; see below) |
| `uniqueFindAndTurnInItems` | `key`, `state` (0 not found, 1 found, 2 turned in) | 435, in this order: `bone_00`–`_29`, `rock_00_grz`–`rock_09_roa`, 190 single orchids (`orchid_<kind>_NN`), 144 cigarette cards, `legendary_fishing_spot_01`–`_14`, `legendary_fish_01`–`_14`, `gator_egg_nest_01`–`_19`, taxidermy orders and exotics |
| `infinateFindAndTurnInItem` | `key`, `foundCount`, `turnedInCount` | `gator_eggs`, `carolina_parakeets` and one other |

Cairn reads all three arrays by their field names and reports `found:<hash>` for each entry that is found (or counted at least once). Packs write `save: found:<name>`, or `found:0x<hash>` when the name isn't known.

**Where the names came from.**
- The decompiled single-player scripts (creativewild/rdr2-scripts-decompiled, game build 1491.50; Rockstar's code, read only for names) were the main source. Every name literal in about 100 collectable-related scripts, plus numbered variants, was hashed against the save's lists. This named all but the cards and four other entries.
- The scripts also show how the game decides which item a spot is: a world spot's scenario point radius is its index in the category (`dino_bones`, `rock_carvings`), and the game turns that index into the item.

**How each kind is tied to Cairn's markers.**
- **Dinosaur bones (30, exact).** femga/rdr3_discoveries (no licence; used for coordinates only) lists the game's map placements (imaps) with world coordinates, including `bone_00`–`bone_29`. For the 21 bones that have one, the placement is within 0.03 map units (a few metres) of marker `bone-(NN+1)`, and the next nearest marker is far away. The other 9 follow the same numbering. So RDOMap's `sp_dino_bone_NN` is the game's `bone_(NN-1)`.
- **Rock carvings (10, by region).** Each name carries its region:
  - `grz`: Mount Hagen and Whinyard Strait
  - `cml`: Bacchus Station and west of Cumberland Forest
  - `bgv`: Owanjila and north of Strawberry
  - `hrt`: Flatneck and Moonstone Pond
  - `roa`: Roanoke and Elysian Pool

  RDOMap's markers 1–10 fall in exactly that region order, two per region. The order inside each pair follows RDOMap, as it did for the bones.
- **Cigarette cards (141, exact).** The 144 cards sit in the list as 12 sets of 12, in the set order of the game's card-collecting script: GUN, ART, LND, GRL, PLT, ACT, AML, VEH, SPT, INV, HOR, PAM. Their names weren't found, so the pack lists their hashes (`CARD_FOUND` in `tools/import_rdr2_story_collectibles.py`). Checked: every card the owner's saves mark found (2 in the 25.4% save, 8 in the 84% one) is a card the same save holds in its inventory (below).
- **Wilderness chests (82 of 83, by position).** The `found` byte of `wilderness_chest_NN` in `uniquefindAndKeepItems` is never set, even for chests the owner opened (treasure loot 01 does set it). The game keeps an opened chest's strongbox as a world object instead. These records are in a struct whose names aren't known: a position (field `0x01166164`, three floats, world metres) and a model (field `0x5FBD29F0`, a model name hash, e.g. `p_strongbox_rusted_01x`). The owner's saves on 2026-12-03 settled it:
  - 20:07 → 21:02, chests 33 and 56 opened: two strongbox records appeared, 2.2 m and 2.5 m from RDOMap's pins.
  - 21:35 → 21:36, chest 57 opened: one appeared, 1.3 m from its pin.
  - Chest 13 has one too (2.1 m), already in the 20:07 save.
  - 22:29: chest 59 is a footlocker (`s_footlocker05x`, 1.7 m), so footlocker models count too. No footlocker lies near any other pin in the owner's saves.

  Other objects (camp chests, a bed chest) lie 5–9 m from some pins, so only strongbox and footlocker models count (`RDR2_STRONGBOXES`, names from femga's object list). Cairn reports `opened:<x>,<y>` for the 5 m cell of each strongbox and the eight cells around it. The importer links each chest pin to its own cell, so a strongbox up to at least 5 m from a pin ticks it. RDOMap's chests 36 and 76 share a spot (Guarma; 75 is 2 m away), so 76 is left unlinked. That also makes the 83rd chest linkable.

  The game doesn't keep every opened chest. In December 2026 the owner opened chest 15, but their save kept no strongbox or footlocker within 300 m of its pin. The nearest chest model was chest 44's footlocker, 210 m away, and the only object near the pin was a first aid kit (`p_firstaidkit01x`, 4.7 m), which the owner doesn't think came from the chest. Chest 15 keeps its usual link, in case another save does keep its strongbox, but it may need ticking by hand. Chests 12 and 22 are kept further from RDOMap's pins than a link reaches: chest 12's footlocker (`s_footlockersnow03x`) 5.7 m away, chest 22's strongbox (`p_strongbox_snow_01x`) 25 m away. The importer links them to the box's own cell (`CHEST_SPOTS`). Chest 30 is kept as a trunk (`p_trunk03x`, 3.3 m from its pin; owner's save, December 2026), so that one trunk model counts too. In the same save it was the only trunk within 10 m of any chest pin, and every other chest-like object within 10 m of a pin (23 in all) belonged to a chest the owner had opened. Chest 40 is kept as a trunk too, a different model (`p_trunkvar01x`, 2.3 m from its pin; owner's save, December 2026), so that model counts as well. Once more it was the only trunk within 10 m of any chest pin. Chests 35 and 52, both opened by the owner (December 2026), keep only an object whose model hash is 0 (no name recorded), 1.6 m and 2.0 m from their pins, so hash 0 counts too. 46 of that save's 152 objects have it, yet within 6 m of a chest pin only those two and chest 83 (1.9 m, next to its strongbox) had one, far more than chance. Chest 60 left a strongbox 1.2 m from its pin in the same save, so it ticks there. Chests 4 and 8, opened too, keep an object of model `0xb66b137a` (name unknown) 2.3 m and 3.9 m from their pins; it is one of only two such objects among the save's 150, so it counts as well. Other trunk models aren't counted, including `p_trunkvar01x_noloot`, which by its name holds nothing. Chest 60, also opened, left nothing within 50 m of its pin, like chest 15. `tools/rdr2_objects_near.py` lists what a save keeps near any pin, or with `'wilderness_chests/*'` the chest-like objects near every pin.
- **Orchids (130 of 187, by order).** Ten kinds have as many RDOMap markers as the game has entries, and these are linked in RDOMap's order. Ghost (11 vs 10), lady slipper (16 vs 15) and sparrow's egg (30 vs 25) are not linked: RDOMap lists extra spots, so its order can't be trusted for them.
- **Legendary fish (14 of 15, by the game's number).** The game's fishing script (`fishing_core.c` in Halen84/RDR3-Decompiled-Scripts, facts only) maps each species' `PROVISION_FISH_<SPECIES>_LEGENDARY` to the numbered collectable `LEGENDARY_FISH_01`–`_14` (`func_244`), and `func_660` marks that number found when the fish is added to the player's inventory, under some conditions (`func_916`, `_COLLECTABLE_INCREMENT_NUM_FOUND`; handing the fish in is a separate turned-in count, `func_245`). Read from the script; only number 12 has been seen in a save. `LEGENDARY_FISH_NUMBERS` in `tools/import_rdr2_story_collectibles.py` pairs each RDOMap fish pin with that number, and the pin's `save:` is `found:legendary_fish_NN`:

  | No. | Pin | No. | Pin |
  | --- | --- | --- | --- |
  | 01 | `catfish-bullhead` | 08 | `pickeral-redfin` |
  | 02 | `pickeral-chain` | 09 | `bass-rock` |
  | 03 | `sturgeon-lake` | 10 | `bass-small-mouth` |
  | 04 | `bass-large-mouth` | 11 | `salmon-sockeye` |
  | 05 | `gar-long-nose` | 12 | `trout-steelhead` |
  | 06 | `muskie` | 13 | `bluegill` |
  | 07 | `perch` | 14 | `pike-northern` |

  The channel catfish has no numbered entry, so its pin ticks only from the compendium (below). `legendary_fishing_spot_NN` is a separate record (the spot, not the fish) and is not used: the 66.0% save has four spots recorded with no fish. The pins also tick from the compendium: the fishing script calls `COMPENDIUM_FISH_CAUGHT` when a fish is caught, so each legendary fish entry `implies:` its marker, all 15 of them (`LEGENDARY_FISH_MARKERS` in `tools/import_rdr2_compendium.py`). Confirmation level of the numbers: probable. The pairs come from the game's script. Two saves of one playthrough (December 2026) agree with it: at 66.0% no fish is recorded; at 66.7% `legendary_fish_12` is 2 (turned in), and the compendium has gained the Legendary Steelhead Trout, number 12 in the script. The compendium gained the Legendary Northern Pike too, and the player had caught both, but `legendary_fish_14` is not set: the numbered entry can miss a catch, the compendium didn't. The other 13 numbers have no save behind them yet.

**Not linked.**
- **Alligator egg nests (one linked):** no position table was found for them (the gator egg script takes each nest's number from map data, not from code). The game has 19 nests (`gator_egg_nest_01`–`_19`) and RDOMap 20 spots. The owner's before/after saves around one egg (2026-12-01) set `gator_egg_nest_12` to found and raised the `gator_eggs` count from 2 to 3. Both saves record the player beside RDOMap's egg 11 (about 3 m away). So RDOMap's numbering is off by one somewhere before 11, and pins are linked only as saves confirm them (`EGG_PINS`). The owner's finished save also has nests 17 and 19 found; their pins aren't known.
- **Treasure hunts (24 of 31 steps linked).** `treasure_hunt_loot_01`–`_24` are the steps of six hunts, in order. The game's scripts name each: the brief for loot 09 is `RCM_BRIEF_DESC_TH_POISON_01`, loot 14's objective is a riddle, and the last of each hunt is "found" (the treasure). Picking up treasure map document NN marks the next step, e.g. `DOCUMENT_TREASURE_MAP_07` marks loot 09.

  | Loot | Hunt |
  |------|------|
  | 01–04 | Jack Hall Gang |
  | 05–08 | High Stakes |
  | 09–12 | Poisonous Trail |
  | 13–15 | Le Trésor des Morts (map, riddle note, treasure) |
  | 16–19 | The Elemental Trail |
  | 20–24 | Landmarks of Riches |

  Checked with the owner's before/after saves around one pickup (2026-12-01). The save gained `DOCUMENT_TREASURE_MAP_07` and `treasure_hunt_loot_09`, and the player was near the Poisonous Trail map 1 area. The Mended Map and Sketched Map have no loot entries. Links are in `TREASURE_LOOT` in `tools/import_rdr2_treasure.py`, on the checklist entries; the approximate treasure pins are not linked.
- **Taxidermy and exotics:** no markers here to match.
- **Dreamcatchers:** most aren't linked yet; see "Dreamcatchers" below.

## Dreamcatchers (all 20 linked)

Finding a dreamcatcher discovers a place. The owner's before/after saves around one dreamcatcher (2026-12-01) moved one hash, `0xCB45F1D9`, from `CMapDiscoverables.NotYetDiscovered` to `Discovered`. Nothing else relevant changed.

- **The discoveries lists** are arrays of name hashes (1,690 places in all, sorted by hash, so their order says nothing). Their array pointers keep the block number in the low 12 bits and the byte offset in the top 12. Cairn reads `Discovered` as `discovered:<hash>`.
- **The game's own numbering.** The game's dreamcatcher script (`discoverable_generic_carriable`) turns a dreamcatcher's index, 0–19, into its discovery hash. This dreamcatcher is index 13. All 20 hashes are in `DREAMCATCHER_DISCOVERIES` in `tools/import_rdr2_story_collectibles.py`.
- **RDOMap's numbering is different.** Each save also records where the player stood (struct `0x660FB7C3`, a big-endian float x, y, z at +16). Both saves put the player beside RDOMap's dreamcatcher 20, about 25 m away, not beside dreamcatcher 14.
- **The positions are in the same script.** A function there returns each dreamcatcher's world position by index. Index 13 is (1562.6, −219.7, 84.5), where the owner stood. Converted to map units, each of the 20 positions lies within 0.025 units (about 5 m) of exactly one RDOMap marker, with the next nearest at least 2.3 units away. That gives `DREAMCATCHER_PINS` for all 20. The owner's earlier find, index 8, is pin 15.

## Graves (used)

The owner sent a save from just before and just after paying respects at one grave (2026-12-01, the finished story save). The one relevant change was a new record in a list of flags: struct `0x2439CA20`, 16 bytes each, holding a u32 value (field `0x7F35E4F5`) and a name hash (field `0x371C022C`). The new record was the hash of `ach_respect_<name>` for that grave. The same list also holds mission hashes and other flags.

- **The nine names** come from the game's scripts (`ACH_RESPECT_<name>`, one per grave). Each pairs one-to-one with RDOMap's nine grave codes (`sp_grave_<initials>`) by the character's initials.
- **Positions agree.** For the six graves that have a named map placement in femga's list, the placement is at our pin for that code, within 0.1 map units.
- **No names in the pack.** The names would spoil the story, so `GRAVE_FLAGS` in `tools/import_rdr2_story_collectibles.py` keeps only the hashes, and the markers say `save: flag:0x...`. Cairn reads every set flag as `flag:<hash>`.

## Compendium (used)

Every save lists the whole compendium, done or not, as seven arrays of small
structs whose first field is `Name` (0xE6E17F14), a name hash. The hash is the
entry's own text label, so the game's text dump (PichotM's `some_gxt_rdr3.txt`
gist) names it: 0xFDA35CF9 is "Nine-Banded Armadillo". For animals and horses it
is also `joaat("cmpndm_<name>")`, the compendium texture name (`cmpndm_armadillo`,
`cmpndm_ampaint`). Each list is recognised by its flag field, not its struct hash:

| Section | Entries | Struct | Counted when |
|---|---|---|---|
| Animals | 178 | 8 bytes: Name, u8 0x1C495A94, u8 0x3D86277B | 0x3D86277B = 1 |
| Fish | 30 | 32 bytes: Name, an array 0xB46D0EF5, u8 0x1C495A94 at +24 | 0x1C495A94 = 1 |
| Horses | 19 | 56 bytes: Name, two arrays, u32 0x7ACCA7EB, u32 0x83907069, u8 0x1C495A94 at +40 | 0x1C495A94 = 1 |
| Plants | 43 | 8 bytes: Name, u8 0x1C495A94 | 0x1C495A94 = 1, or any stat about the plant above 0 |
| Weapons | 64 | 8 bytes: Name, u8 0xD46AA2A6 | 0xD46AA2A6 = 1 |
| Equipment | 79 | 8 bytes: Name, u8 `owned` (0x4B93008B) | owned = 1 |
| Gangs | 6 | 56 bytes: Name, two arrays, u32 0x5FC13848, 0x29521227, 0xC31E113A, 0x5EA4FBD2 | any counter > 0 |

**Checked against the game's menu (2026-12-02).** A new game at 20.5% (Chapter 2) whose
compendium menu read Animals 27 of 178, Equipment 4 of 77, Fish 0 of 30, Gangs 2 of 6,
Plants 6 of 43, Horses 7 of 19, Weapons 10 of 63, Cigarette Cards 3 of 144 ("59 of 560").
The save gives exactly those counts once:

- animals count by 0x3D86277B, not 0x1C495A94: 27 entries have it, 26 have both;
- plants also count when the stats table (records of `{stat hash, subject hash}` at field
  0xD8D74974 and an s32 at 0xB411FA7E) has a stat above zero for the plant: Blackberry had
  flag 0 and a stat of 1, and was the menu's sixth plant. The plant struct's bytes after the
  flag are padding, not a second flag.

The menu's Equipment total is 77; the save lists 79 and the checklist 78 (one unnamed entry
is left out), so one listed piece of equipment doesn't count in the menu. Which one isn't known.
Cigarette cards are the compendium's eighth section; Cairn tracks them as map markers.

Earlier reading, before that check: in a save at 84% (Chapter 4), 0x1C495A94 is set for 73 animals, 7 fish, 13
horses and 19 plants; 29 weapons and 17 pieces of equipment are set; all six gangs
have counters (the last looks like a kill count: 151 Lemoyne Raiders). Animals
have a second flag, 0x3D86277B, set on 81: all 73 counted plus 8 more. Between
two saves a week of play apart, the only change was the Grizzly Bear gaining
0x3D86277B, so it reads as "seen" and 0x1C495A94 as the menu's "discovered"
(not yet checked against the in-game count). There is no separate study, kill
or skin stage. The horse u32s (0 to 4) are not used.

Two entries have no label in the text dump and are left out: weapon 0x7EECF078
(listed between the Schofield and Otis Miller's revolvers) and equipment
0x7FEA9DBA (probably the Horseman Gun Belt, the only Horseman piece missing).
`tools/import_rdr2_compendium.py` builds the checklist from a save's lists and the
text dump; facts are `compendium:0x<hash>`.

The same save also keeps the 43 achievements (struct 0x12923096, Name `ACH_*`)
and, per finished mission, a completion time (struct 0x03A83D72, u32 0x4CA303AA);
neither is used yet.

## Legendary animals (used)

A save from just after killing and skinning the Legendary White Bison (2026-12-03) differs from
the previous one in three ways for it: the compendium entry (0x87D038CE) gains the discovered
flag (0x3D86277B; 0x1C495A94 stays 0), and the inventory gains "Legendary White Bison Pelt"
(item 0x78945008) and "Legendary Bison Horn" (0x858942A7). Item hashes are the items' own text
labels, so each legendary's pelt, hide or skin is found by its label in the game text dump.

The 16 legendary animal markers tick from either: their compendium entry `implies:` the marker
(`tools/import_rdr2_compendium.py`, `LEGENDARY_MARKERS`), and each marker's `save:` is its pelt
(`tools/import_rdr2_story_collectibles.py`, `LEGENDARY_PELTS`). The pelt leaves the inventory
when sold, but Cairn never unticks. The discovered flag may also be set by spotting or studying
the animal before a kill; the old 84% save has six legendaries discovered and two of those also
with 0x1C495A94, which was not resolved.

## Cigarette cards in the inventory

Cards live in the player's **inventory**. This is the struct `0x8CE2CF3F` (its name is unknown), 48 bytes per item:

- the item's name hash at +24
- a u64 count at +40
- 64-bit ids at +8 and +16

Its fields are named only by hashes (`0xF50C1B43` is the item, `0x02B6478E` the count). A card's item name is `document_cig_card_<set>_<number>`:

| Set | Code | Set | Code |
|-----|------|-----|------|
| Amazing Inventions | `inv` | Fauna of North America | `aml` |
| Artists, Writers & Poets | `art` | Flora of North America | `plt` |
| Breeds of Horses | `hor` | Marvels of Travel & Locomotion | `veh` |
| Fairest Flowers & Gems of Beauty | `grl` | Prominent Americans | `pam` |
| Famous Gunslingers & Outlaws | `gun` | Stars of the Stage | `act` |
| The World's Champions | `spt` | Vistas, Scenery & Cities of America | `lnd` |

- **Where the names came from.** The pattern came from a RedM resource's card images (Sadicius/tilp-hdrp-collectablecards, used only for the naming hint). The set codes were found by hashing every 2–5 letter code against the save's item list. Only the 12 above give whole sets of 1–12; the longer "hits" are single random collisions.
- **The numbers match the wiki's.** The game's own text for each card (a public text dump, PichotM's `some_gxt_rdr3.txt` gist, keyed by the hash of `<item>_desc`) reads, for example, "An illustration of Black Belle" for `gun_8`. Every one of the 141 card markers was checked this way, and each names the same card as the wiki row its marker came from. The only differences are spelling ("Agnès"/"Agnes") and one the wiki calls a Bluejay where the game says Bluebird (Fauna #3).
- **What it shows.** The inventory holds the cards the player **has**: 2 in the 25.4% save and 8 in the 84% one. It was used to check the card hashes above. Cairn links card markers to the found state instead, which stays set after a card leaves the satchel. The reader still reports carried items as `item:<hash>`.
- **Not linked.** Fairest Flowers #1 has no marker. The source's two duplicate entries turned out to be Famous Gunslingers #1 and Flora #10, so they are now linked like the rest.

Stat records (`statId`, `Data`) are in the save too, unmapped. `tools/rdr2_stats_dump.py` prints them (or, given two saves, only the ones that changed) to find which stat is which challenge counter; the single-player challenges (README: Challenges, ticked by hand) are probably counters here, which is not yet confirmed. Stat names are plain upper-case words hashed with joaat, found by hashing guesses against the owner's save (December 2026): `KILLS`, `HEADSHOTS`, `SHOTS`, `HITS`, `HITS_PEDS`, `DEATHS`, `ANIMAL_KILLS`, `SKINNED`, `FISH_CAUGHT`, `CAUGHT`, `ROBBED_CASH`, `TIMES_HOGTIED`, `TIMES_LASSOED`, `DISARMS`, `EATEN`, `COLLECTED`, `USED`, `WINS`, `WEAPON_ACCURACY`, `RANK` and `POINTS` (RANK and POINTS share 14 subjects, with values like 50, 7, 13 and 14, not yet identified), and the ammo types `AMMO_REVOLVER`, `AMMO_PISTOL`, `AMMO_SHOTGUN` and `AMMO_REPEATER` are subjects of `KILLS`, `SHOTS`, `HITS` and `HEADSHOTS`. `tools/rdr2_save_diff.py` compares two saves across every table, to see whether a finished challenge step is stored as a record of its own (not yet checked). Which stats the challenge steps read is still open, except for one step. Subjects can be hashed names too: `POKER_HAND` (`0x9c570679`), `DOMINOES_HAND` (`0x20c6fd84`) and `DOMINOES_GAME` (`0x5655e7a6`). Gambler 1, "Win 5 hands of poker", is `WINS` for `POKER_HAND` reaching 5: in the owner's saves of December 2026 it went from 3 to 5 over two won hands, and the game completed the step at the second win, so the challenge reads the lifetime counter (`RDR2_STAT_GOALS`; the pack links the step with `save: stat:poker_hand_wins:5`). Other counters moved in the same pair of saves (`WINS` for two unnamed subjects, and stats `0x5a13ac35` and `0xfea07010` for poker, probably hands played) but are not used.
