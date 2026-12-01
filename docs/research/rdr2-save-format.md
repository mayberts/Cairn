# Red Dead Redemption 2 (PC) save format

Checked 2026-12-01 against the owner's own PC saves: a 25.4% autosave after "Pouring Forth Oil IV" (February 2020) and an 84% autosave after "American Venom", the last story mission (July 2021). Both have a copy, and each copy reads the same. Read by `cairn/saves.py` (format `rdr2`).

## Sources

- **The owner's saves.** Everything below was confirmed on them.
- **Dxian998/RDR-Save-Crypto** (MIT). This says the file is a 0x110-byte header and an AES-256-ECB body, with no extra rounds. Cairn's reader is written separately with `cryptography`, and no code was copied. Like RDR1, the key is built into the game. Cairn takes it from `CAIRN_RDR2_SAVE_KEY` and never ships it.
- **definitelynotcrab/rdr2_asl**, a LiveSplit autosplitter that has no licence. Its table of mission ids and names was used as a lead. Each id was then hashed and looked up in the owner's saves. Only the facts (which id is which mission) are used, and they are written out in `tools/import_rdr2_missions.py`. None of its code or wording is used.
- **femga/rdr3_discoveries** (no licence). Its game asset names were hashed to find the names `bone_NN` and `wilderness_chest_NN` (below). Nothing from it is used in Cairn.
- **jeanropke/RDOMap and RDR2CollectorsMap** (Unlicense). Their item names were hashed the same way. They use their own names, not the game's, so nothing matched.
- **Cigarette card names:** see "Cigarette cards" below.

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

**Mapping to the checklist.** The 84% save is a finished story, so every main mission should be in it. 114 checklist entries match an id that is in that save, and their order fits the story chapter by chapter. Two more ("Of Men and Angels I" and "II", `rcld21`/`rcld22`) come from the autosplitter table only; they are optional, and the owner didn't play them. Ids were confirmed by hashing:

- **Everything in the autosplitter table** that the save has.
- **Short id patterns** tried exhaustively: 2–4 letters plus digits, and `r` plus 4 letters plus digits. This found the ids the table lacks:
  - `rmud31`/`rmud32` (Pouring Forth Oil I and II; the table has III as `rmud33`)
  - `rmary1`/`rmary3` (We Loved Once and True I and III)
  - `rbnp10` (The Course of True Love I)
  - `rdst62` (Mrs. Sadie Adler, Widow II)
  - `mr52`, `mr53`, `ab21`, `be22` (Farming and Fatherhood for Beginners, Motherhood, A New Jerusalem)

**Not linked yet:** Good, Honest, Snake Oil; Lost and Not Quite Found; Fatherhood and Other Dreams; Archeology for Beginners; Honor, Amongst Thieves; The Landowning Classes; The Best of Women. The 84% save has finished ids that aren't mapped (`mry1`, `mry3`, `rhmrb`, `rehec1`, `rmob02`, `rbch11`, `rabi22`, two unresolved hashes and others), and some of these are probably those missions. A pair of saves from just before and just after one of them will settle it (`tools/check_rdr2_save_key.py --all` lists them).

## Cigarette cards (used)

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
- **What it means.** The save shows cards the player **has**: 2 in the 25.4% save and 8 in the 84% one, so the 25.4% save's cards are still there later. Cards bought in cigarette packs count too. Cairn ticks the card's map marker: `save: item:document_cig_card_gun_8`.
- **Not linked.** The two "unconfirmed" duplicate markers have no card number. Three cards have no marker (Famous Gunslingers #1, Flora #10, Fairest Flowers #1).

## Collectables (found, not used yet)

Also in `CODE`, a struct with three arrays:

| Array | Item | Contents so far |
|-------|------|-----------------|
| `uniquefindAndKeepItems` | `key` hash, `found` (u8) | 106 items: 24 unknown, then `wilderness_chest_01` to `_82` in order |
| `uniqueFindAndTurnInItems` | `key` hash, `state` enum | 435 items: `bone_00` to `bone_29` first (dinosaur bones), then 405 unknown |
| `infinateFindAndTurnInItem` | `key`, `foundCount`, `turnedInCount` | `gator_eggs` and two unknown counters |

The 84% save has one bone (`bone_02`) in state 2, two "keep" items found, and 14 turn-in items in state 1. The game's numbering (`bone_00` to `bone_29`) is not RDOMap's (`sp_dino_bone_1` to `_30`), and it isn't known which is which. Mapping these needs a save from just before and just after picking up one known item. Dreamcatchers, rock carvings and graves have not been found by name yet. Orchids and other inventory items can be read from the inventory, but they say which kinds the player has, not which pin.

`CMapDiscoverables` (`Discovered` and `NotYetDiscovered` lists) and stat records (`statId`, `Data`) are there too, unmapped.
