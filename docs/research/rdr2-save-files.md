# RDR2 PC save files: can Cairn read story progress from them?

Checked 2026-11-30. The question: is there an open-source parser for Red Dead Redemption 2 **PC story-mode** save files, and could Cairn use one to tick story progress automatically (missions, dinosaur bones, dreamcatchers, rock carvings, cigarette cards, legendary animals and fish, treasure, completion %)?

## Summary

- **Fact: the container is solved and openly implemented.** Four independent open-source codebases decrypt and re-encrypt PC `SRDR3nnnn` saves and agree on the layout: a 0x110-byte plaintext header, then an AES-256-ECB body that decrypts to an `RSAV` container holding RAGE PSO frames (`PSIN`/`PMAP`/`PSCH`/`PSIG`), each guarded by a `CHKS` record (Jenkins one-at-a-time, signed bytes, seed `0x3FAC7125`). The frames embed their own schema, so fields can be found by structure and member name hashes rather than by fixed offsets.
- **Fact: no open tool reads the progress Cairn tracks.** The two working field-level editors (DanCarrillo11/UniversalSaveEditor and Lucasifium/universal-save-editor, both GPL-3.0) read cash, honor, cores, inventory, horses, 17 history statistics, bounties, the nine challenge ranks and compendium flags. DanCarrillo's field reference excludes mission progress from its statistics section and documents no mission fields anywhere; the Rust port adds none. None of the tools decodes dinosaur bones, dreamcatchers, carvings, cigarette cards, legendary animals, treasure or completion %. One research tool (JuliPodie, MIT) locates the script save's `missions` array, but it names only one mission (`fud1`) and does not publish a mission-ID table.
- **Inference: the data is probably there.** RAGE parser dumps (alexguirre/rage-parser-dumps, MIT) list save structures such as `CMapDiscoverablesSaveStructure`, `CSaveCollectables`, `CSaveCompendium` and `CBaseStatsSaveStructure`. Community stat-name lists include `STORY_MISSIONS_COMPLETED` and `LEGENDARY_FISH_CAUGHT`. Whether story collectibles are stored in these structures or in opaque script globals was not established. Finding out needs controlled before/after saves from a real game.
- **Legal: there is a risk.** Every decoder embeds a Rockstar AES key, and Rockstar's EULA (as quoted from a Steam-hosted copy) forbids reverse engineering and decompiling. Reading one's own save offline is low-profile, but Cairn would be shipping a decryption key and decoding logic.
- **Verdict.** Nothing usable off the shelf. A save-reading feature would be a research project: map mission and collectible flags from saves the owner makes themselves, then write a small reader. **Recommendation: don't build it now.** Keep manual ticking and Steam achievement sync. If it is revisited, start with a one-off experiment: decrypt two of the owner's own saves on their PC with an existing MIT tool, and diff them around one collectible pickup.

## Candidates

| Candidate | Lang | Licence (quoted) | Last commit | Reads | Story progress? | Notes |
|-----------|------|------------------|-------------|-------|-----------------|-------|
| [DanCarrillo11/UniversalSaveEditor](https://github.com/DanCarrillo11/UniversalSaveEditor) | Python (Qt) | GPL-3.0 (`LICENSE`, "GNU GENERAL PUBLIC LICENSE Version 3") | `dca6afb` 2026-11-01; RDR2 work 2026-10-15 to 10-17 | Cash, honor, cores and XP, weight, inventory, weapon condition, horses, compendium flags, 17 stats, clock, bounties, catalog unlocks | **No.** `docs/RDR2_FIELDS.md` documents no mission fields, and its statistics section says "Mission progress … [is] excluded" | Most thorough field work. Edited saves have not been tested in-game (its own docs say so). Build 1491 schema. |
| [Lucasifium/universal-save-editor](https://github.com/Lucasifium/universal-save-editor) | Rust (egui, also WASM) | GPL-3.0 | `af173df` 2026-11-30; RDR2 `2e7c4ee` 2026-11-13 | Port of the above (credited in `THIRD_PARTY_NOTICES.md`), plus challenge ranks (`CSaveChallengeLinear`) and compendium names | **No** | Active. The browser build runs locally. Same "not yet tried in the game" note in `GAMES.md`. |
| [JuliPodie/rdr2-savegame-reader](https://github.com/JuliPodie/rdr2-savegame-reader) | C# (.NET 10) | MIT ("Copyright (c) 2026 juliPodie") | `6595bfa` 2026-08-28 (2 commits) | Container codec, PSO schema and block discovery, diffing two saves, a `missions` array locator | **Partly**: finds the mission array, but only `fud1` is named | Research MVP that deliberately keeps semantics opaque. Experimental mission merger is not wired into the CLI. |
| [Dxian998/RDR-Save-Crypto](https://github.com/Dxian998/RDR-Save-Crypto) | Python | MIT ("Copyright (c) 2026 Dxian998") | `3edf0af` 2026-09-01 | Decrypt, encrypt and rehash for PC, PS4 and Xbox One; RSAV directory listing | No | Crypto only. The README prints the keys. The README's seed hex `0x3FA9E745` is a typo; the code uses `1068265765` = `0x3FAC7125`. |
| [hupose/rdr2-xbox-save-converter](https://github.com/hupose/rdr2-xbox-save-converter) | Rust | MIT ("Copyright (c) 2026 hupose") | `aa1664b` 2026-09-11 | Xbox to PC conversion, strict RSAV v3 and 10-CHKS validation | No | Deliberately ships **no** keys: the user supplies them. That is a useful pattern for Cairn. |
| [hzhreal/HTOS](https://github.com/hzhreal/HTOS) `data/crypto/rstar_crypt.py` | Python | GPL-3.0 | `41fe219` 2026-11-26 | GTA V and RDR2 crypt and checksum (PS4 focus, PC key present) | No | Discord bot for PS4 saves. Source for others' container facts. |
| [Zhaxxy/rdr2_enc_dec](https://github.com/Zhaxxy/rdr2_enc_dec) | Python | **none** (all rights reserved) | `b215d8a` 2024-04-17 | PS4 decrypt and encrypt | No | PS4 only, and no licence. |
| [SyDevTeam/rdr2view](https://github.com/SyDevTeam/rdr2view) | C++ (Qt) | GPL-3.0 | `5e7c7c5` 2023-02-26 | Plaintext save **title** only (`SavegameData.cpp` reads 260 header bytes) | No | README: "rdr2view will not be developed anymore!" |
| [Goneberg/Rdr2-save-manager](https://github.com/Goneberg/Rdr2-save-manager) | Python (+ .exe) | **none** | 2026-09-22 | Backs up `SRDR*` files | No | Useful only as corroboration of the save paths. |
| loon24/red-dead-redemption-2-trainer-x64, ManufacturingAwaken/rdr-save-editor, Trizefia/RDR2-Outfit-Manager | — | — | 2026 | — | — | **Malware-lure pattern.** Download portals, external "download" sites, a password-protected zip, and a `.py` "source" of 84 bytes. Not opened, and not to be used. |
| XB36Hazard RDR2 Save Editor; "Save Editor – Money and Honor – Save Inspector" (Nexus mod 10686) | — | not established | — | money, honor, stats (per search snippets) | not established | nexusmods.com is blocked by the proxy. No linked source was found. |

Related open data:

| Resource | Licence | What it gives |
|----------|---------|---------------|
| [alexguirre/rage-parser-dumps](https://github.com/alexguirre/rage-parser-dumps) `dumps/rdr3/b1491.50.json` (HEAD `78b3adf`, 2026-10-31) | MIT ("Copyright (c) 2020 alexguirre") | The game's parser structure names, members and types, including the save structures (see below). Dumped from the game executable. |
| [femga/rdr3_discoveries](https://github.com/femga/rdr3_discoveries) (`477aaac`, 2026-09-14) | **none** (facts only, at best) | `AI/EVENTS/stat_values.lua`: about 400 stat names with hashes, mostly Online. `graphics/minimap/discoveries/README.md`: 284 `MAP_*` discovery hashes (legendary animal and fish icons, no bone, dreamcatcher or carving entries). `Stats/Challenges/`. |
| [Halen84/RDR3-Decompiled-Scripts](https://github.com/Halen84/RDR3-Decompiled-Scripts) (`f7cb7ef`, 2026-06-17) | **none**; decompiled Rockstar scripts | DanCarrillo cites it for `Global_40` indices. It is copyrighted game code: **do not use or copy**. Not downloaded. |

GitHub repository search was used with about 20 queries, plus a GitLab project search. Codeberg, Nexus Mods, PCGamingWiki, rockstargames.com, store.steampowered.com, web.archive.org and universalsaveeditor.com were refused by the proxy.

## Details

### Where the saves live

- **Path.** `%USERPROFILE%\Documents\Rockstar Games\Red Dead Redemption 2\Profiles\<profile id>\`, which is OneDrive's Documents folder when Documents is redirected. Sources:
  - hupose README ("把目标文件复制到 `%USERPROFILE%\Documents\Rockstar Games\Red Dead Redemption 2\Profiles\<Profile ID>`");
  - rdr2view `AppEnv.cpp:73` (Documents + `Rockstar Games\Red Dead Redemption 2`);
  - Goneberg's `.pyw` lines 86–89 (Documents and OneDrive variants, then a `Profiles` subfolder).
- **Files.** Story slots are `SRDR3nnnn`.
  - hupose `src/lib.rs` `pc_name()` accepts `SRDR3` plus 4 digits and maps Xbox slots 14 and 15 to `SRDR30014` and `SRDR30015`.
  - The search summary of universalsaveeditor.com says `SRDR30000 … SRDR30015`.
  - rdr2view also filters `PRDR*` (photos).
  - Which slot numbers are autosave and which are manual: **unconfirmed**.
- **Steam vs Rockstar Launcher.** That the Steam build also runs through the Rockstar Games Launcher is widely reported but was not confirmed from a primary source here. rdr2view reads separate registry keys (`Rockstar Games\Red Dead Redemption 2` and `…\Red Dead Redemption 2 Steam`, `AppEnv.cpp:222–294`), but the same Documents path for both. A different save path for Steam copies is **unconfirmed**: only third-party save-location sites claim a Steam `userdata` path.
- **Cloud saves.** hupose's README says to "暂时关闭 Rockstar Games Launcher 云存档" (temporarily turn off Rockstar Games Launcher cloud saves) before importing, which implies Rockstar cloud saves exist. A search snippet of PCGamingWiki says saves sync with Rockstar's cloud. Whether Steam Cloud is used is **unconfirmed** (store and PCGamingWiki pages were blocked).

### Format, as implemented by those who parse it

The sources agree. They are JuliPodie `Rdr2PcSaveCodec.cs`, hupose `src/lib.rs`, HTOS `rstar_crypt.py`, Dxian998 `rdr2_crypto.py`, and Lucasifium `src/fmt/rdr.rs` (module comment).

- **Header, 0x110 bytes, plaintext.**
  - `u32` 4 (big-endian `00 00 00 04`);
  - the save title in UTF-16LE at 0x4..0x104;
  - the date at 0x104;
  - a header checksum at 0x10C (Jenkins one-at-a-time over the reversed version word and the date).
- **Body.** AES-256-ECB, no padding, with one fixed key per platform (PC, PS4, Xbox One). PS4 has a 0x120 header, and Xbox One is encrypted from byte 0. There is **no compression** in any implementation. The key is a 32-byte constant that every tool embeds or asks the user to supply. It is deliberately not reproduced here.
- **Decrypted body: `RSAV` v3.**
  - Header 0xB0 bytes and a directory of 9 blocks. hupose lists the block IDs, and checks a tag on each payload: `CODE` and then `S000`…`S008`.
  - The file ends with `ENDS`.
  - There are exactly **10 `CHKS` records** (hupose and DanCarrillo).
  - `CHKS` is a 0x14-byte record, `"CHKS" 00000014 <len> <hash>`. The hash is Jenkins one-at-a-time over signed bytes, seed `0x3FAC7125`, computed over the region with the length and hash words zeroed.
  - hupose notes that older saves have other valid block sizes.
- **Inside each region: a RAGE PSO frame.**
  - `PSIN` is the data, `PMAP` the block map, `PSCH` an embedded schema of structure and member name hashes, types and offsets, and `PSIG` the signatures.
  - The schema makes the data self-describing. DanCarrillo and Lucasifium find every value through it, never by searching for numbers.
  - Parser names use case-sensitive Jenkins hashes, and game item and stat names use lowercase hashes (DanCarrillo `docs/RDR2_FIELDS.md`).
- **Script save ("script globals").** It is a block with root structure hash `0x41D6F894` (build 1491). Its cells are 8 bytes wide and line up with the script variable `Global_40`.
  - Fields known so far: honor at attribute struct +280, camp funds `Global_40.f_4283.f_325`, bounties from `f_358`, horse slots `f_1095`.
  - These indices come from decompiled scripts (DanCarrillo `SOURCES.md`) and are **build-specific**.
  - JuliPodie's analyzer finds a PSO array field whose name hash is joaat("missions") (type 0x0D). Each element is a 12-byte record keyed by a mission script-name hash, and only `fud1` is resolved (`Rdr2PsoSchemaAnalyzer.cs` `LocateMissionRecords`, `KnownMissionScripts`).
- **Native (code-side) structures.** These are in the parser dump b1491.50, read for this note. Ones that look relevant to Cairn:
  - `CBaseStatsSaveStructure`: arrays of `{statId, Data}` per type. `HONOR_CURRENT` and `GANG_SAVINGS_CASH` are read from here by both editors.
  - `CMapDiscoverablesSaveStructure {Discovered, NotYetDiscovered}`.
  - `CSaveCollectables` → `CSaveCollectables__ArraysOfSavedData {uniquefindAndKeepItems, uniqueFindAndTurnInItems, infinateFindAndTurnInItem}`, with items `{key, found}` / `{key, state}` / `{key, foundCount, turnedInCount}`.
  - `CSaveCollectableCategory {key, collectableItems}`. A separate `CSaveCollectableCategoryMP` exists.
  - `CSaveCompendium` (animals, equipment, fish, gangs, herbs, horses, weapons).
  - `CSaveChallenges` and `CSaveChallengeLinear {rank}`.
  - `CSaveJournal {writtenJournalEntries}`.
  - `CMasterVersionSaveStructure {labeledBuildVersion, saveVersion, scriptVersion}`.
- **Openly documented?**
  - No standalone specification exists.
  - The most complete prose is in DanCarrillo's `docs/RDR2_FIELDS.md` and `docs/ROCKSTAR_PC.md`, and in Lucasifium's `rdr.rs` module comment, both GPL-3.0.
  - JuliPodie's README describes a method: one controlled change, then a diff.

### Stats and collectibles

- femga's stat list includes the story-relevant names `STORY_MISSIONS_COMPLETED` (0x16C67E7D), `MISSIONS_PROGRESSED`, `LEGENDARY_FISH_CAUGHT` (0xE4BF7CA8), `COLLECTIBLES_COLLECTED`, `LAST_MISSION_NAME` and `HONOR_*`.
  - The list mixes Online and story stats, and it does not say which are kept in a story save.
  - There is no stat for bones, dreamcatchers, carvings or cigarette cards in it.
- The Steam stats are a separate matter. ADR 0003 records that RDR2's 100 Steam `AchievementStat_n` stats are unnamed, so Steam cannot fill this gap either.
- Hypotheses, unverified and needing a real save diff:
  - bones, dreamcatchers and carvings may show up as `MAP_COLLECTABLE_*` hashes in `CMapDiscoverablesSaveStructure.Discovered`. The earlier note found those hash names in blnStudio/bln_map_discoveries; femga's list has none.
  - cigarette cards may show up as inventory or `CSaveCollectables` keys;
  - legendary animals may show up as compendium or `MAP_ANIMAL_LEGENDARY_*` discovery entries;
  - missions may show up as `missions` array entries keyed by script name.

## Legal notes (not legal advice)

- **Rockstar EULA.** rockstargames.com/eula and the Steam-hosted copy (`store.steampowered.com/eula/eula_Rockstar`) were both blocked here. A web-search summary of that Steam copy, "last revised March 31, 2010", quotes the licence conditions as forbidding the user to "Reverse engineer, decompile, disassemble, prepare derivative works based on or otherwise modify the Software, in whole or in part". 2014 news coverage of GTA V modding bans quotes the same clause. **The current text was not read from a primary source.**
- **What the risk covers.**
  - Reading one's own save file is not obviously "modifying the Software".
  - But the key and format knowledge were obtained by reverse engineering, and the AES key is Rockstar's.
  - Several authors deliberately avoid shipping the key: hupose makes users paste it from a public post, and JuliPodie does not ship save samples.
  - Copyleft also matters. DanCarrillo, Lucasifium and HTOS are GPL-3.0, so porting their code would make the ported part GPL. JuliPodie, Dxian998 and hupose are MIT.
  - The decompiled-scripts repository is plain Rockstar code with no licence. Indices derived from it are already in the GPL tools.
- **Exposure.** Story mode is offline, and nothing is sent to Rockstar. The risk is to the Cairn project (distributing a key and a decoder), not to the owner's account.

## Not established

- Which slots are autosave and which are manual, and whether the Steam build ever writes saves elsewhere or uses Steam Cloud.
- Where story collectibles, mission completion and the 100% completion figure are stored. No tool decodes them. The candidate structures above are inferences from the parser dump.
- A table from mission script names (like `fud1`) to the wiki mission names that Cairn's `story.yaml` uses. Building one from game files or decompiled scripts carries the licence concern above. Building one by playing would need one save per mission.
- Whether the formats and script-global indices hold across game builds. The tools target build 1491 (the newest RDR2 dump in rage-parser-dumps), and the `RSAV` block sizes vary between older saves.
- Whether any editor's written saves load in-game. This does not matter for read-only use.
- Nexus-hosted tools (XB36Hazard, Save Inspector), PCGamingWiki, Rockstar's support pages and EULA: all blocked by the proxy.
- Whether Rockstar Social Club exposes story-mode progress online. Not investigated.

## Recommendation

**Fact.**

- PC saves sit in `Documents\Rockstar Games\Red Dead Redemption 2\Profiles\<id>\SRDR3nnnn` on the gaming PC.
- They are AES-encrypted, self-describing RAGE PSO containers, and several MIT or GPL tools decrypt and walk them.
- No tool extracts missions or any Cairn collectible category, and no open mapping from save keys to those items exists.

**Inference.**

- The game very likely saves this progress. The parser dump shows map-discovery, collectable, compendium, stats and a script `missions` array.
- Mapping it is feasible, but it is new reverse-engineering work. It needs about one controlled save pair per item type, and arguably per item, plus a hash-to-name table for 144 cards, 30 bones and about 120 missions.
- The likely sources for such a table are game-derived, which runs into the EULA.
- Cairn's server cannot see the PC's disk, so any automation needs something running on the PC.

**Options for Cairn.**

1. **Nothing (keep manual ticks plus Steam achievements).** Zero risk. This is current behaviour.
2. **Manual upload in the web UI.** The user uploads `SRDR3nnnn` and the server decodes it.
   - Needs a decoder in Cairn: AES needs a new dependency such as `cryptography`, or a pure-Python AES. The Rockstar key would be in the repo, or supplied by the user as server configuration, as in hupose.
   - Saves would hold personal data: the profile ID is in the folder name, and the parser dump's `CPlayerPedSaveStructure` has `GamerIdHigh`/`GamerIdLow` and `Position` members, so the file itself probably holds an account ID and the player's position.
   - Still useless until the mapping work is done.
3. **PC companion uploader.** A small script or tray tool watches the `Profiles` folder and POSTs either the raw file or extracted done-keys to a new authenticated `/api/.../sync/save` route. Per ADR 0003, it would only add done marks, tagged with source `save`.
   - Extracting on the PC keeps the key and parser out of the server.
   - It is a second program to distribute and maintain, on Windows.

**Recommendation.**

- Do **not** add save sync now. There is nothing to map the decoded data onto, and the work is game-build-specific reverse engineering with an EULA shadow.
- If the owner wants to pursue it, run a time-boxed **local experiment on their own PC**, outside Cairn's repo:
  1. copy a save;
  2. pick up one dinosaur bone, one cigarette card and finish one mission, saving after each;
  3. decrypt the copies with JuliPodie's MIT tool (`verify`, `inspect`, `diff`);
  4. see whether the changes land in `CMapDiscoverablesSaveStructure`, `CSaveCollectables`, stats or the `missions` array.
- Only if that shows clean, named keys would option 3 be worth designing, with the user supplying the key and extraction done on the PC. Record the decision in an ADR first.
