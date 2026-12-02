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
| `RDR2ZOMBIESAVE<n>.SAV` | One Undead Nightmare save slot. Same format and the same 83 blocks as a story save. The title is a place (for example `1/12/2026 12:17, BLACKWATER`) instead of a mission. |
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

## Undead Nightmare

Checked against one save, `RDR2ZOMBIESAVE0.SAV`, made just after the first mission.

- **Same records as the story.** Its missions are `gDeed` records like story missions: group `0x001`, state 3 when done. Record `0x01001` (mission 1) is done, and `geLastMission` is 1. That is "Love in the Time of Plague".
- **Mission numbers overlap with the story.** Records for missions 2, 3 and 4 exist with state 0. Nothing in the file marks it as an Undead Nightmare save: the small flag blocks (`gbGameProgression`, `giSaveLoadFlags` and so on) look alike in both kinds.
- **So the file name decides.** A name containing `ZOMBIE` gives facts `undead-mission:<n>` instead of `mission:<n>`. The browser sends the file name with the upload (`X-Save-Name`). A save whose progress matches nothing on the page it's uploaded to is refused, with a hint to use the other mode's page, so an Undead Nightmare save can't tick story missions.
- **All 14 missions are now linked** (`UNDEAD_SAVE` in `tools/import_rdr1_missions.py`), from the game's own Undead Nightmare script (see below).
- **Other changes in this save:** five `0x013` records (numbers 18, 22, 32, 38 and 43, state 0), probably Survivor missions now on offer, and one `gaQuestData` slot (2) in state 6. Not mapped yet.

## Undead Nightmare missions (from the game's script)

The decompiled Xbox 360 Game of the Year scripts (Red-Mods/RDR2-Decompiled-Scripts, made with Magic RDR; read only for facts) include Undead Nightmare's main script, `main_z`.

- **Quest table.** It fills a table of 38 quests. Each has a giver, an objective, a mission script (`RCM_Bonnie1` …) and a cutscene. The table index is the `gaQuestData` slot, and a slot's state 6 means done: in the owner's zombie save, after the first mission, slot 2 (`blackwater1`) is the only slot at 6. The strands, by slot:

  | Slots | Giver |
  |-------|-------|
  | 0–1 | MACKENNA |
  | 2–5 | BLACKWATER |
  | 6–7 | SETH |
  | 8–11 | MERCHANT |
  | 12–14 | BONNIE |
  | 15–18 | MARSHAL |
  | 19–21 | MISSING |
  | 22–23 | RICKETTS |
  | 24–27 | MOTHER |
  | 28–30 | RETURN |
  | 31–37 | SASQUATCH |

- **Story deeds.** The story itself has four `gDeed` milestones (group `0x001`, numbers 1–4). The journal code shows the order.
  1. Deed 1 opens the story ("Love in the Time of Plague").
  2. Step 3 waits for the last slot of most strands (14, 18, 37, 7, 11, 5, 21) and ends with deed 2.
  3. Step 4 starts the MOTHER strand.
  4. Step 5 waits for slots 27, 1 and 23 and ends with deed 3. Deed 4 is the last.
- **Mapping to the wiki's 14 missions.** Each wiki mission's giver (from its page) picks the strand, and the strand's last slot is linked, so a mission never ticks before the game counts it done. "American Imperialism" (going to Mexico, which needs the other missions first) is deed 2, "A Civilized Man" deed 3, and "On a Pale Horse" deed 4.
  - **Confirmed by a save:** only "Love in the Time of Plague".
  - **Read from the game's logic:** the strand slots.
  - **Inferred from that order:** deeds 2–4.
- **Story saves** have the same quest slots (`quest:<n>`). The story's quest table (in `rdr2init`, the same global) holds the 19 Strangers as strands over slots 0–76. Each strand's giver and subject match exactly one wiki Stranger: CANNIBAL is American Appetites, HORSELOVE is Who Are You to Judge? (Jeb's "love" is his horse), KILLERPIMP is Eva in Peril, ABANDONED is Flowers for a Lady. Each is linked by its last slot (`STRANGER_SAVE` in `tools/import_rdr1_missions.py`). None is confirmed by a save yet: the owner's story saves have no Strangers done.

## Collectables (read; links built locally)

Cairn reads these from story and Undead Nightmare saves (`cairn/saves.py`):

| Fact | Where |
|------|-------|
| `bit:<group>:<bit>` | `gPlayerData`: u32 16 at 260, then 16 groups of bits every 8 bytes from 268 ("social club" flags: gang hideouts, bounties, rare weapons, Undead Nightmare cemeteries and towns, and more) |
| `scrap:<outfit>:<bit>` | `gOutfits`: u32 31, then 31 records of 72 bytes; the scraps found are bits of the u32 at +4 |
| `treasure:<n>` | `gRDR2_Stats` stat 357 (a float, treasure hunts done; they are done in order, so `n` = 1 … that) |
| `undead-treasure:<n>` | `gAmbientMissions` record 3, u32 at +8 (10 means all five) |

**Which mode a save is.** `gAmbientMissions` holds four challenge records of 144 bytes, with the name at +16: `AM_SS`, `AM_MH`, `AM_SU` and `AM_TH` in a story save, `AMZSS`, `AMZMH`, `AMZFH` and `AMZTH` in Undead Nightmare. Cairn now uses these to tell the modes apart and falls back to the file name.

**Where the facts came from.** These offsets come from RDRMap's in-browser save import, read for facts the same way as the file format above. They were checked on the owner's saves: the counts and markers match, and the challenge names tell the zombie save apart.

**Which fact means which marker** is RDRMap's own table, part of that script, and is keyed by RDRMap's marker keys. RDRMap has no licence, so the table is never copied into Cairn. `tools/import_jeanropke_rdr1.py`, the personal-use map importer, reads it from RDRMap's site at run time and writes the `save:` links into the local pack it builds. Linked:
- **Story:** treasure hunts (9), gang hideouts (8), bounties (20), outfit scraps (44).
- **Undead Nightmare:** cemeteries (5), towns (20), treasure (5).

**Not linked:**
- **Missing person rescues:** RDRMap counts them ("at least N rescued"), which doesn't say which marker.
- **Undead Nightmare outfit scraps:** they may be on either of two outfit records.
- **Weapons, chests and supply boxes:** the save doesn't record them.

None of these is confirmed by an owner's save yet: the owner's saves have none of them done.

## Not done yet

Outfits, gang hideouts, bounties, treasure, herbs and challenges. The way to map each is the same: compare saves from before and after a known event.
