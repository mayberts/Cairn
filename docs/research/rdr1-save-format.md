# Red Dead Redemption (PC) save format

Checked 2026-12-01 against the owner's own saves from the 2024 PC release: `RDR2SAVE0.SAV` (after story mission 6), `RDR2SAVE1.SAV` (after mission 2) and `RDR2EXTRAS.SAV`. Read by `cairn/saves.py`.

## Sources

- **The owner's saves.** Everything below was confirmed on them, including every offset, the checksum, the decryption and the block list.
- **jeanropke's RDRMap.** Its in-browser save import (`assets/RdrSaveImportService-*.js`) was read to learn where to look: the header checks, that the body is AES-ECB with a fixed key applied 16 times, and the block-list layout. That code has no licence, so none of it is used. Cairn's reader was written from these facts and checked against the saves. The mapping of saves to checklist entries below was worked out independently from the saves.
- **No open-source parser or format document was found.** The tools that exist are closed save editors (XB36Hazard's RDR Save Editor, X3T-Infinity), and RDR2 projects such as rdr2view use a different format.

## Files

| File | Contents |
|------|----------|
| `RDR2SAVE<n>.SAV` | One story save slot (about 110 KB). Despite the name, these are Red Dead Redemption saves; "RDR2" is the game's internal name. |
| `RDR2EXTRAS.SAV` | Save version 5, two blocks: `CheatState` and `Avatars`. No progress. |

They live in `Documents\Rockstar Games\Red Dead Redemption\Profiles\<id>\`.

## Layout

All numbers are little-endian.

| Offset | Size | Meaning |
|--------|------|---------|
| 0 | u32 | 1 |
| 4 | u32 | CRC-32 (zlib) of bytes 32 to the end |
| 8, 12 | u32, u32 | File size − 32, twice |
| 16 | 16 | Unknown (looks like two 64-bit timestamps or pointers) |
| 32 | 8 | `METAXTR\0` |
| 40 | 16 | Unknown |
| 56 | … | UTF-16LE title, e.g. `28/11/2026 16:40, miss6_short` (save time and the last story mission) |
| 1336 | u16 | Save version (7 for story saves) |
| 1338 | u16 | Block type: 0 means the data is not encrypted |
| 1340 | u32 | Number of data blocks (83 in a story save) |
| 1344 | … | Data |

**Encryption.** When the block type is not 0, the data's whole 16-byte blocks are AES-256-ECB decrypted **16 times** with the same 32-byte key. A trailing partial block is stored plain. The key is built into the game; Cairn takes it from `CAIRN_RDR1_SAVE_KEY` and never ships it. ECB shows: in an early save, 4,467 of 7,064 16-byte blocks are the same ciphertext, which is sixteen zero bytes encrypted. A wrong key fails cleanly, because the block list will not parse.

**Blocks.** After decryption the data is a run of `u32 name length, ASCII name, u8 1, u32 size, size bytes`, with nothing left over. A story save has 83 named blocks. These matter for progress:

| Block | Size | What it holds (so far) |
|-------|------|------------------------|
| `gDeed` | 15,408 | u32 count (275), u32 0, then 56-byte records. See below. **Used for story missions.** |
| `gaQuestData` | 9,608 | u32 200, u32 0, then 48-byte records whose first u32 is a state. It did not change between missions 2 and 6, so it is probably Strangers or side quests. Not mapped yet. |
| `gRDR2_Stats` | 5,576 | u32 696, u32 0, then 8-byte stat records holding a float. Counters (several went from 2.0 to 6.0 between the two saves). |
| `gaHerbs` | 16,008 | u32 1000, u32 0, then 16-byte records, one per herb picked. |
| `gOutfits`, `gAmbientMissions`, `gaBeatTrackingData`, `gPlayerBounties`, `gSC_Challenges`, `gRC_<place>` (one per town or region), `geLastMission` (u32, last story mission), … | | Not mapped yet. |

## Story missions (`gDeed`)

Each 56-byte record begins `u32 id, u32 state`. A finished story mission has state 3, and its id is `(mission number << 12) | group`.

| Group | Mission numbers | Checklist part |
|-------|-----------------|----------------|
| `0x01` | 1–24 | New Austin, up to and including "On Shaky's Ground" |
| `0x11` | 25–41 | "We Shall Be Together in Paradise" (the boat to Mexico), then Nuevo Paraíso |
| `0x21` | 42–48 | West Elizabeth |
| `0x31` | 49–57 | Beecher's Hope and the final mission |

The evidence that mission number N is entry N of `packs/rdr1/story/checklists/story.yaml`:

- **57 numbers for 57 missions.** That is the number of story missions in the checklist, which is ordered as the Red Dead Wiki lists them, by region and mission giver.
- **The group boundaries line up.** All three fall exactly where that list changes region (24, 41 and 48).
- **The saves match.** The save titled "miss2" has missions 1–2 at state 3, and the "miss6" save has 1–6: Exodus in America, then Bonnie MacFarlane's first five missions. Records 16–19 are the ones that changed between them.

This is strong but not proof for every mission inside a group. Later saves will confirm it (`tools/check_rdr1_save_key.py` lists the numbers a save has done). `tools/import_rdr1_missions.py` writes `save: mission:<n>` on each story entry in this order, and stops if the count is not 57.

Other deed groups (`0x003`, `0x004`, `0x095`, small ids such as `0x392`) are other activities. Records 95–99 appeared with state 3 between the two saves and are probably ambient jobs or challenges from Bonnie's missions. These need more saves to identify.

## Not done yet

Strangers, Undead Nightmare (its saves were not available), outfits, gang hideouts, bounties, treasure, herbs and challenges. The way to map each is the same: compare saves from before and after a known event.
