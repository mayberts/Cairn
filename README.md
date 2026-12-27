# Cairn

A self-hosted companion for tracking progress across games: collectibles and hidden items on interactive maps, with per-category progress. Story checklists and platform achievement sync are next.

Each game is a **game pack**: YAML data in `packs/<game>/` holding the game's maps and one or more modes (such as Story and Online), each with its own categories, markers and progress. The app is a generic renderer, so adding a game means adding a pack, not changing code. Maps are optional, and each is either a tiled map or a single image, so checklist-only games and games with many small location maps fit too. See [docs/pack-format.md](docs/pack-format.md) and [docs/GLOSSARY.md](docs/GLOSSARY.md).

Included:

| Game | Mode | Contents |
|------|------|----------|
| Red Dead Redemption 2 | Story | 123 story missions by chapter, with chapter spoiler hiding, from the [Red Dead Wiki](https://reddead.fandom.com/wiki/Missions_in_Redemption_2) (CC BY-SA). Collectible positions: dinosaur bones, dreamcatchers, rock carvings, graves, wilderness chests, orchids, alligator eggs, and legendary animals and fish (approximate areas), from [jeanropke/RDOMap](https://github.com/jeanropke/RDOMap) (Unlicense). 143 cigarette cards from [Z-eus/RDR2-Cigarette-Card-Location](https://github.com/Z-eus/RDR2-Cigarette-Card-Location) (Apache-2.0). Story treasure hunts: a checklist of all 29 steps of the 8 hunts with clues adapted from the Red Dead Wiki (CC BY-SA), plus 21 approximate pins placed on the named places using RDOMap's place data; no open source has exact treasure positions. The 90 single-player challenges, and a **100% completion** checklist mirroring the game's Total Completion screen, both from the Red Dead Wiki (CC BY-SA): its entries that Cairn already counts ("any 50 animal species", "all 20 dreamcatchers", the collector Stranger strands) tick themselves, and the rest are ticked by hand. |
| Red Dead Redemption 2 | Online | Collector items (6 daily cycles), treasure maps, legendary animals and fast travel: 1,658 markers imported from [jeanropke/RDR2CollectorsMap](https://github.com/jeanropke/RDR2CollectorsMap) (Unlicense). |
| Red Dead Redemption | Story | 41 Steam achievements (synced). 57 story missions in 5 spoiler-hidden parts, and 19 Strangers, from the [Red Dead Wiki](https://reddead.fandom.com/wiki/Missions_in_Redemption) (CC BY-SA). The 40 ambient challenges (Sharpshooter, Survivalist, Master Hunter, Treasure Hunter; Red Dead Wiki, CC BY-SA). Checklists only for now: no openly licensed map source yet. |
| Red Dead Redemption | Undead Nightmare | 10 Steam achievements (synced). 8 main and 6 side missions, and the 20 challenges (Undead Hunter, Undead Treasure Hunter, Undead Sharpshooter, Four Horses of the Apocalypse), from the Red Dead Wiki (CC BY-SA). |
| Grand Theft Auto V | Story | 43 Steam achievements (synced) from GTA V Enhanced (Steam app 3240220), including the Rockstar Editor and Director Mode ones. A **100% completion** checklist (58 entries: story, Franklin's 24 Strangers and Freaks, hobbies and pastimes, miscellaneous tasks and friend activities) from the [GTA Wiki](https://gta.fandom.com/wiki/100%25_Completion_in_GTA_V) (CC BY-SA); Collectible checklists, with where to find each: 50 letter scraps, 50 spaceship parts, 50 stunt jumps, 10 Epsilon tracts, 30 nuclear waste barrels, 30 submarine pieces and 27 peyote plants (plus the 7 golden ones), and Michael's 12 and Trevor's 29 Strangers and Freaks missions, from the GTA Wiki (CC BY-SA). The 100% entries for those three tick once enough of the collectibles are ticked, and the flight stunts entry from its achievement; the rest by hand. **Map:** Rockstar's own San Andreas map (atlas, satellite and dark looks, loaded from Rockstar at runtime) with 354 pins from the GTA Wiki's interactive maps (CC BY-SA), calibrated onto it: every letter scrap, spaceship part, Epsilon tract, nuclear waste barrel, submarine piece, Under the Bridge, Knife Flight, monkey mosaic and store hold-up is a pin that ticks its checklist entry, plus the 50 stunt jump spots (not tied to entries; the wiki numbers them differently). Peyote plants and Strangers and Freaks have no pins. Under the Bridge (50), Knife Flights (15), monkey mosaics (50) and store hold-ups (19) are checklists too. |
| Grand Theft Auto V | Online | 34 Steam achievements (synced): the "GTA Online:" ones plus the hidden heist ones (see [docs/research/gta5-sources.md](docs/research/gta5-sources.md)). Collectible checklists from the GTA Wiki (CC BY-SA), with where to find each: 100 action figures, 54 playing cards, 50 signal jammers, 10 movie props, 9 media sticks, 100 LD Organics product and 25 snowmen (no pins: the wiki gives places in words). **Map:** the same Rockstar San Andreas map as Story, with the 50 stunt jumps and 20 store hold-ups as pins that tick their checklists, and LS Tags' 30 spray cans and 30 poster spots as layers that start hidden (they're daily). |
| Grand Theft Auto VI | Story | Collectible checklists from [GTAVIMap](https://jeanropke.github.io/GTAVIMap/)'s data (its author permits reuse), 1,477 entries, each a pin on a map of Leonida (gtadb.org's map, CC BY 4.0, loaded from the GTA Wiki; [`tools/add_gtadb_map.py`](#map-tiles) makes it sharp up close), ticked by hand (console only, so no Steam sync): cocaine flamingos, doubloons, luxury watches, 18 sets of collectible cards, magazines, WAiNK scans, Geographies of Trash, diving, odds and ends, stunt jumps, base jumps, Knife Flights and Under the Bridges. Each entry and pin notes the nearest area, and 749 of them (every collectible card) where exactly to look. See [docs/research/gta6-sources.md](docs/research/gta6-sources.md). |
| Stardew Valley | Main | 49 Steam achievements (synced). Community Center bundles (29 bundles, 125 items), museum donations (95), fish (71, with season, time, place and weather), cooking (81) and crafting recipes (143), from the [Stardew Valley Wiki](https://stardewvalleywiki.com/) (CC BY-NC-SA 3.0, see below). No map. |
| The Elder Scrolls V: Skyrim Special Edition | Main | Collectible checklists from [UESP](https://en.uesp.net/) (CC BY-SA 2.5, see below), each linked to its UESP article: the 90 skill books by skill, with where every copy is; Dragonborn's 7 Black Books; the 14 Dragon Priest masks (10 base game, 4 Dragonborn); the 24 Stones of Barenziah; the 11 dragon claws (with the Dragonborn Amethyst Claw's two halves), with each door's combination; the 18 Daedric artifacts the Daedric quests give (Oblivion Walker needs 15; some quests give a choice); the 3 Elder Scrolls (2 from Dawnguard); Dawnguard's 4 Aetherium Shards and the Aetherium Forge (Lost to the Ages); the 13 treasure maps (one from Dragonborn), with where each map is and UESP's directions to its chest; the 54 word walls, by hold; the 13 Standing Stones and Solstheim's 6 All-Maker Stones; the 46 Nordic ruins, the 22 Dwarven ruins, the 32 forts (UESP's military forts: civil war forts, towers and redoubts), the 26 mines, the 19 civil war military camps, the 15 ships and shipwrecks, the 6 docks and lighthouses, the 10 Daedric shrines, the 20 towers (Imperial and Nordic), the 10 bandit and Forsworn camps, the 72 towns, minor settlements, farms, mills and shacks, the 92 caves, the 61 shrines of the Divines (by Divine), the 24 dragon mounds, the 18 inns (with each innkeeper), the 6 stables, the 40 landmarks (peaks, mountain ranges, groves, clearings and passes), the 4 Orc strongholds, the 12 giant camps and the 11 dragon lairs, by hold; the 104 Thieves Guild Shadowmarks UESP lists, by city (Whiterun, Riften, Markarth, Solitude, Windhelm, Raven Rock and Irkngthand); the 9 houses you can own (5 city houses, Hearthfire's 3 plots and Dragonborn's Severin Manor), with where each is, how to get it and a city house's price and housecarl; Blackreach's 44 Crimson Nirnroot plants, by landmark (A Return to Your Roots needs 30; Blackreach has no map here, so no pins); 91 unique weapons and armour pieces (UESP's Unique Weapons and Unique Armor, Creation Club items left out), with where each is; and 258 quests in 11 quest lines (main quest, the four factions, both sides of the civil war, Daedric, side quests, Dawnguard, Dragonborn), radiant and miscellaneous ones left out. Ticked from your saves (`.ess`; see "Save files"), or by hand. The 75 Steam achievements sync from Steam, and those for completing a quest tick the quest too. **Map:** Bart's parchment map of Skyrim from [UESP](https://en.uesp.net/wiki/File:SR-map-Skyrim_DE.svg) (CC BY-SA 2.5), its German labels translated into English and rendered sharp to close zoom ([`tools/skyrim_map/`](tools/skyrim_map/README.md)), with approximate pins for the 10 mainland masks, all 24 Stones of Barenziah, the dragon claws, the Daedric artifacts (where each quest hands it over), the Elder Scrolls, the Aetherium Shards and Forge, the treasure map chests, the houses, the word walls, the Standing Stones, the Dwarven ruins (all but Blackreach, which is underground), the Nordic ruins, the forts, the mines, the military camps, the ships, the docks and lighthouses, the Daedric shrines, the towers, the camps (two on Solstheim), 91 of the caves (ten on Solstheim; Darkfall Passage is in the Forgotten Vale), the landmarks (ten on Solstheim), 71 of the settlements (Japhet's Folly is a separate worldspace), 60 of the shrines of the Divines and all 24 dragon mounds (most at UESP's game coordinates; Auriel's shrine in the Forgotten Vale has no pin), the inns, the stables, the Orc strongholds, the giant camps, the dragon lairs, 84 of the unique weapons and armour pieces, each ticking its checklist entry; where 248 of the 258 quests start (their giver, or where a follow-on quest begins), one layer per quest line, each ticking its quest; the Shadowmarks, around each city's crest (Whiterun's and Riften's laid out as on UESP's city maps, shrunk); and 310 skill book copies (all 90 books), any copy's pin ticking its book; and, as layers that aren't counted, the 19 Nirnroot clusters UESP names and its 7 stalhrim deposit sites on Solstheim (19 deposits) ([`tools/skyrim_pins.py`](tools/skyrim_pins.py)). The Dragonborn masks, word walls, All-Maker Stones, Dwarven ruins, Amethyst Claw, Black Books, Severin Manor, Saering's Watch lair, five Nordic barrows, three forts, three mines, the Strident Squall wreck, Northshore Landing and Raven Rock's Shadowmarks and the Dragonborn quests' starts are pinned on a second map, a sketch of Solstheim drawn for Cairn ([`tools/skyrim_map/solstheim.py`](tools/skyrim_map/solstheim.py)). See [docs/research/skyrim-sources.md](docs/research/skyrim-sources.md). |
| Baldur's Gate 3 | Main | The 54 Steam achievements (29 hidden, shown as secrets until done) from the [Baldur's Gate 3 Wiki](https://bg3.wiki/) (CC BY-SA 4.0 or CC BY-NC-SA 4.0), each linked to its wiki entry. The wiki gives no Steam API names, so they are ticked by hand until you add them with your own key (see "Re-import" below). **Maps:** four image maps (Wilderness for Act 1, the Underdark, the Shadow-Cursed Lands for Act 2, Baldur's Gate's Lower City for Act 3) in Larian's game textures, which are not in this repo or the image: `tools/add_bg3_maps.py` downloads them into your own data volume for your own use (see "Map tiles" below). Until then the maps are blank. See [docs/research/bg3-sources.md](docs/research/bg3-sources.md). |

## Run locally

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

```bash
CAIRN_EDITING=1 uv run python -m cairn
```

Then open http://127.0.0.1:8000.

## Run with Docker Compose

Each push to `main` publishes an image to the GitHub Container Registry as `ghcr.io/mayberts/cairn` (`linux/amd64` and `linux/arm64`). Tags: `latest`, `sha-<commit>`, and `X.Y.Z` / `X.Y` for `vX.Y.Z` git tags.

Copy [`compose.yaml`](compose.yaml) and [`.env.example`](.env.example) to the host (on Unraid, paste them into a new Compose Manager stack). Rename `.env.example` to `.env` and fill it in: the Steam API key and the sign-in settings all go there, and it never goes in git. Then:

```bash
docker compose pull
```

```bash
docker compose up -d
```

`compose.yaml` labels the container with Cairn's icon and a WebUI link for Unraid's Docker and Compose Manager pages. If your setup ignores the labels, paste the icon URL in by hand: `https://raw.githubusercontent.com/mayberts/Cairn/main/web/icons/cairn-512.png`.

Everything Cairn writes lives in `./data`:

- `data/cairn.db`: progress.
- `data/packs/`: game packs. They are copied from the image on first start. Markers you add in the app are saved here.

A newer image brings its pack updates into `data/packs` on start, without losing your changes:

- new games and new files (such as a new checklist) are copied in;
- `game.yaml`, `mode.yaml` and checklists are replaced with the new version, unless you edited them yourself, in which case yours is kept;
- marker files are merged: markers you placed or edited stay as they are, and new bundled markers are added. A bundled marker you deleted stays deleted.

What was installed is recorded in `data/packs/.cairn-bundle.json`. The first upgrade from an image without that record saves any file it replaces as `<name>.bak`. The log lists what was installed, updated or kept.

Upgrading from the first release (packs without a game level) is automatic. Old packs are moved to `data/packs/.legacy/`, markers you placed are merged into the new layout, and saved progress is carried over.

To build from source instead of pulling:

```bash
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

## Sharing with friends

With `CAIRN_AUTH=steam`, everyone signs in with their Steam account. Steam confirms who they are, Cairn never sees a password, and friends need no API key of their own. Each person has their own progress, and the server's `STEAM_API_KEY` syncs everyone's achievements. Their Steam profile's game details must be public.

Who may sign in is set by `CAIRN_USERS`: `*` (as in `.env.example`) lets anyone with a Steam account in, with no approving; a list of SteamID64s restricts it; empty means admins only. Only admins can edit markers. Background sync only covers players who signed in within the last 30 days, so one-off visitors stop using your Steam API quota.

1. Give Cairn a public **HTTPS** address through a reverse proxy, such as SWAG, Nginx Proxy Manager or a Cloudflare Tunnel on Unraid, pointing at port 8000.
2. In `.env`, set:
   - `CAIRN_AUTH=steam`;
   - `CAIRN_PUBLIC_URL`, the exact address people open, such as `https://cairn.example.com`;
   - `CAIRN_ADMINS`, your SteamID64;
   - `CAIRN_USERS`, `*` for anyone, or a list of your friends' SteamID64s.
3. `docker compose up -d`, open the address and sign in. The first time the first admin in `CAIRN_ADMINS` signs in, the progress you saved before sign-in existed (the `default` profile) moves to your account.

Sessions last 30 days and are stored on the server (hashed), so signing out ends them at once. Removing someone from `CAIRN_USERS` ends their access too. Each sign-in is bound to the browser that started it, and changes sent from other websites are refused.

## Configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `CAIRN_EDITING` | `0` | `1` enables adding, moving and deleting markers from the UI. Without sign-in, anyone who can reach the app can edit; with `CAIRN_AUTH=steam`, only `CAIRN_ADMINS` can. |
| `CAIRN_PACKS_DIR` | `./packs` (image: `/data/packs`) | Where packs are loaded from and edits are written. |
| `CAIRN_SEED_PACKS_DIR` | unset (image: bundled packs) | Packs copied into `CAIRN_PACKS_DIR` at startup when missing there. |
| `CAIRN_DB` | `./data/cairn.db` (image: `/data/cairn.db`) | SQLite progress database. |
| `CAIRN_WEB_DIR` | `./web` | Static UI files. |
| `STEAM_API_KEY` | unset | Steam Web API key (https://steamcommunity.com/dev/apikey). Turns on Steam achievement sync. Keep it out of the repo. |
| `CAIRN_RDR1_SAVE_KEY` | unset | 64 hex digits. Turns on Red Dead Redemption (PC) save import: upload a save to tick off finished story missions. The key is built into the game and Cairn does not ship it; see "Save files". Keep it out of the repo. |
| `CAIRN_RDR2_SAVE_KEY` | unset | 64 hex digits. The same for Red Dead Redemption 2 (PC) saves, with that game's own key. Keep it out of the repo. |
| `CAIRN_ONEDRIVE_CLIENT_ID` | unset | Application (client) ID of your Microsoft Entra app. Turns on fetching saves from OneDrive (see "Saves from OneDrive"). Not a secret. |
| `CAIRN_ONEDRIVE_TENANT` | `common` | Your Directory (tenant) ID for a single-tenant app, or `common`, `organizations` or `consumers`. |
| `CAIRN_ONEDRIVE_MINUTES` | `10` | Minutes between checks of each linked save. `0` leaves only **Check now**. |
| `CAIRN_SECRET_KEY` | unset | Encrypts stored OneDrive sign-ins. Unset, Cairn generates a key file, `cairn-secret.key`, next to the database. Changing it means everyone connects OneDrive again. |
| `CAIRN_AUTH` | `none` | `steam` requires everyone to sign in through Steam (see "Sharing with friends"). `none` is for a single user on a trusted network: no accounts. |
| `CAIRN_PUBLIC_URL` | unset | The address people open Cairn at. Required with `CAIRN_AUTH=steam`, because Steam returns to it after sign-in. |
| `CAIRN_ADMINS` | unset | Comma-separated SteamID64s that may sign in and edit markers when sign-in is on. The first one takes over pre-sign-in progress. |
| `CAIRN_USERS` | unset | `*` lets any Steam account sign in. A comma-separated list of SteamID64s restricts it. Unset means admins only. |
| `CAIRN_SYNC_HOURS` | `6` | Background Steam sync interval. `0` turns background sync off; **Sync now** still works. |
| `CAIRN_HOST` / `CAIRN_PORT` | `127.0.0.1` / `8000` | Listen address. |

Progress is kept per profile, game and mode (`?profile=name` on the progress API, default `default`). The UI uses the default profile.

## Save files

Some games can read progress straight from a save file. Pick the file in the **Save file** panel, or drop it anywhere on the page, and Cairn ticks off everything the save shows as done. Like Steam sync, it only ever adds ticks, and it never re-ticks something you unticked (ADR 0003). The file is read and thrown away, not stored. In Chrome and Edge the picker reopens in the folder you last picked a save from.

**Red Dead Redemption (PC).** Saves are `RDR2SAVE<n>.SAV` in `Documents\Rockstar Games\Red Dead Redemption\Profiles\<id>\` (`RDR2EXTRAS.SAV` holds cheats, not progress). Story missions, Strangers and all Undead Nightmare missions are read, and so are the Treasure Hunter and Undead Treasure Hunter challenge ranks (from the count of treasures found). If you build the local RDRMap map (below), its treasure hunts, gang hideouts, bounties, outfit scraps, cemeteries and towns are ticked from saves too. The saves are encrypted with a key built into the game, which Cairn does not distribute. Set `CAIRN_RDR1_SAVE_KEY` to it, then check it against one of your saves:

```bash
CAIRN_RDR1_SAVE_KEY=... uv run python tools/check_rdr1_save_key.py RDR2SAVE0.SAV
```

The format is described in [docs/research/rdr1-save-format.md](docs/research/rdr1-save-format.md).

**Red Dead Redemption 2 (PC).** Saves are `SRDR3<nnnn>` files (no extension) in `Documents\Rockstar Games\Red Dead Redemption 2\Profiles\<id>\`; autosaves and manual saves both work. Story missions are read (all 123, linked to the game's own mission ids), and so are Stranger missions (82 of 85 parts). So are treasure hunt steps (24 of 31). Map markers are ticked for collectables the save marks found: cigarette cards, dinosaur bones, rock carvings and graves (checked against the game's own data), plus most orchids (by the map data's order). Wilderness chests tick from the opened strongbox or footlocker the game keeps at each chest's spot (82 of 83). Dreamcatchers are read too (all 20). Challenge steps are ticked by hand except the few a stat counter settles (so far, Gambler 1, "Win 5 hands of poker"); `tools/rdr2_stats_dump.py` (below) is how more get mapped. Alligator eggs are read, but each egg is linked to its pin only once a save has confirmed it (one so far). The compendium is read too: seven checklists in a Compendium group (animals, fish, horses, plants, weapons, equipment and gangs, 416 entries, as the game's menu shows them) tick each entry the game counts as discovered. Legendary animals' map pins tick too, from their compendium entry or from their pelt in your inventory (upload once while you're carrying it). Legendary fish pins tick from the save's own numbered entry for the fish (14 of the 15 pins; the channel catfish has none). That pairing comes from the game's script; one save with a legendary fish caught (the steelhead trout) agrees with it. Most animals, the wild horse breeds and most plants have **Show where to find it on the map**, which draws where they spawn (RDOMap's Red Dead Online data: the same world, though not every spawn matches Story mode). Set `CAIRN_RDR2_SAVE_KEY` to the game's save key, then check it:

```bash
CAIRN_RDR2_SAVE_KEY=... uv run python tools/check_rdr2_save_key.py SRDR30000
# or in the container, where the key is already set: copy the save in, then check it
docker cp SRDR30000 cairn:/tmp/ && docker exec cairn python tools/check_rdr2_save_key.py /tmp/SRDR30000
```

If a map pin you've done doesn't tick (a wilderness chest, say), list the objects the save keeps near it. The output has no key or personal data, so it's safe to share:

```bash
docker cp SRDR30000 cairn:/tmp/ && docker exec cairn python tools/rdr2_objects_near.py /tmp/SRDR30000 wilderness_chests/chest-15
```

To help map the single-player challenges, `tools/rdr2_stats_dump.py` prints the save's stat counters (hashes and numbers only, so it is safe to share). Give it two saves, taken before and after you do one thing in the game, and it prints just the counters that changed:

```bash
docker cp SRDR30014 cairn:/tmp/ && docker cp SRDR30015 cairn:/tmp/ && docker exec cairn python tools/rdr2_stats_dump.py /tmp/SRDR30014 /tmp/SRDR30015
```

To find where the game records an event that isn't a stat (a finished challenge step, say), `tools/rdr2_save_diff.py` compares two saves table by table and lists only the records that changed. Take a save, do one thing in the game, take another, and run it with the earlier save first. The output holds hashes and numbers only, so it is safe to share:

```bash
docker cp before/SRDR30002 cairn:/tmp/before && docker cp after/SRDR30006 cairn:/tmp/after && docker exec cairn python tools/rdr2_save_diff.py /tmp/before /tmp/after
```

The format is described in [docs/research/rdr2-save-format.md](docs/research/rdr2-save-format.md).

**The Elder Scrolls V: Skyrim (PC).** Nothing to set up: upload a save (`.ess`) from `Documents\My Games\Skyrim Special Edition\Saves\` (the older Legendary Edition's saves, in `Documents\My Games\Skyrim\Saves\`, work too). Cairn ticks off skill books the save marks read (either copy of a book counts), Dragon Priest masks, dragon claws, Daedric artifacts, Black Books and Elder Scrolls held in any inventory (yours, a container's, a mannequin's; the Oghma Infinium and the Black Books also once read, as the Oghma vanishes then, the Skeleton Key once Blindsighted is done, as it goes back to Nocturnal, and an Elder Scroll once the quest that brings it is done, as it may have been sold), the first Aetherium Shard once Arkngthamz's is claimed and the rest once something is forged at the Aetherium Forge, and Stones of Barenziah whose gem the save shows taken from its spot, which still counts after you hand the stones to Vex. A quest ticks once the save has a stage done that finishes it (from UESP's journal tables); a few can't be told apart in the save (the civil war's fort sieges are one quest in the game, and each side shares its missions) or list no finishing stage, so those 31 are ticked by hand. The mask, stone and quest rules are worked out from UESP's notes on the format, not yet checked against a real save: if one doesn't tick (or ticks too soon), run `tools/skyrim_save_check.py` on the save (`docker cp "Save 12.ess" cairn:/tmp/s.ess && docker exec cairn python tools/skyrim_save_check.py /tmp/s.ess`) and share its output, which holds form ids and counts but no names. Saves up to 64 MB are accepted. See [docs/research/skyrim-sources.md](docs/research/skyrim-sources.md).

**Stardew Valley.** Nothing to set up: saves are plain XML. Upload the main file in `%AppData%\StardewValley\Saves\<Name>_<number>\` (Windows), `~/.config/StardewValley/Saves/` (Linux) or `~/.local/share/StardewValley/Saves/` (macOS): the one named like the folder, not `SaveGameInfo`. Cairn ticks off fish caught, items shipped, museum donations, dishes cooked, recipes crafted at least once and Community Center bundle ingredients (standard bundles; a remixed bundle that isn't in the checklist is skipped). Saves can be large, so up to 50 MB is accepted. See [docs/research/stardew-save-format.md](docs/research/stardew-save-format.md).

### Saves from OneDrive

If your saves sync to OneDrive (a Documents folder backed up by OneDrive does this), Cairn can fetch the save itself: it checks the file every `CAIRN_ONEDRIVE_MINUTES` and imports it when it changes, the same import as an upload. Cairn only asks for permission to read your files.

Set it up once on the server, by registering an app in Microsoft Entra:

1. Open https://entra.microsoft.com, then **Identity** > **Applications** > **App registrations** > **New registration**. Name it `Cairn`. For an account in your own Microsoft 365 organisation, pick "Accounts in this organizational directory only"; to allow personal Microsoft accounts as well, pick the option that includes them. Leave the redirect URI empty.
2. Under **Authentication**, **Add a platform** > **Mobile and desktop applications**, and enter the redirect URI `<CAIRN_PUBLIC_URL>/auth/onedrive/callback`, e.g. `https://cairn.example.com/auth/onedrive/callback`. (That platform makes Cairn a public client using PKCE, so there's no client secret to keep. Without `CAIRN_PUBLIC_URL`, the address is the one you open Cairn at.)
3. Under **API permissions**, add **Microsoft Graph** > **Delegated permissions** > `Files.Read` and `offline_access`. (`User.Read` is added by default; it can stay or go.)
4. Set `CAIRN_ONEDRIVE_CLIENT_ID` to the app's **Application (client) ID**. For a single-organisation app, set `CAIRN_ONEDRIVE_TENANT` to its **Directory (tenant) ID**. Restart Cairn.

Then each player, in the **Save file** panel of a mode that reads saves:

1. **Connect OneDrive** takes you to Microsoft's sign-in page. Sign in with the account your saves sync to, and Microsoft sends you back to Cairn.
2. Fill in the folder, relative to the top of your OneDrive, and the save's file name, then **Save**. For example `Documents/Rockstar Games/Red Dead Redemption 2/Profiles/1234ABCD` and `SRDR30015`. You can also paste the folder's address from OneDrive on the web, and Cairn turns it into the path. (In OneDrive for work or school, the top level is a library called Documents, so a backed-up Documents folder is `Documents/…` here, even where the web address shows `…/Documents/Documents/…`.) A name with `*` picks the newest match, so `SRDR3*` follows whichever save the game wrote last.
3. **Check now** imports it straight away. After that Cairn checks by itself, and only downloads the file when OneDrive says it changed.

The sign-in is kept as an encrypted refresh token in the database. It's left out of backups, and **Disconnect** deletes it. You can also revoke Cairn's access from your Microsoft account. With sign-in on, background checks only cover players who've signed in within 30 days, as for Steam. The design is recorded in [ADR 0005](docs/adr/0005-onedrive-save-sync.md).

## Backup and export

The **Backup** panel at the bottom of the sidebar:

- **Download backup** saves all your progress, every game and mode, as a JSON file: what's done, when and by what (you, Steam or a save file), what you unticked, your notes and your spoiler reveal level. Steam links, sign-in and OneDrive connections aren't included.
- **Restore…** adds a backup's progress to yours, on this server or another. It never removes or unticks anything: entries already done keep their date, and a reveal level you've already set stays. Restoring the same file twice adds nothing.
- **Export this mode as a spreadsheet (CSV)** lists every entry in the mode with done, when and who ticked it. Entries past your reveal level that aren't done are named "Hidden entry".

For a full server backup, copy the database file (`CAIRN_DB`, `data/cairn.db` by default) while Cairn is stopped.

## Using the map

- Click a marker to see its notes and links and to mark it found. Found markers fade, or disappear with **Hide found**.
- The **⌖** button under the zoom buttons jumps to the nearest unfound marker to the middle of the map, among the categories shown, and opens it. Press it again for the next nearest; dragging the map starts over from where you are. With only landmarks shown (say, **Show none**, then **Trappers**), it jumps to the nearest landmark instead. For RDR2 Story, the **Services** group has trappers, fences, butchers, gunsmiths, stables, general stores, doctors, post offices, saloons, barbers, tailors, photo studios and bait and tackle; turn one on and ⌖ finds the nearest.
- Zoomed in, markers become map pins with an icon for what they are (a chest, a bone, a card…), the point on the spot; zoomed out they are coloured dots, so towns don't turn into a pile of pins.
- The **☰** button under it opens **Left near here**: the 15 closest unfound markers to the middle of the map, of every tracked kind (including categories you've hidden, marked so), with how far and which way. It follows the map as you move and drops each one as you mark it found; pick one to go to it (its category is shown again if hidden). Distances need the map's `metres_per_unit` (RDR2 has it); other maps give directions only. It stays open until you close it.
- **Switch game:** click the game's logo at the top of the sidebar for a list of every game, with your progress in each (over all its modes). A game with several modes (Story, Online, Undead Nightmare) shows a tab per mode under its logo. Cairn opens where you last were, and each game in the mode you last used.
- Each game has its own colours, and games on Steam show their Steam logo and banner (loaded by your browser from Steam's CDN; nothing is stored).
- Click a group heading in the sidebar (Landmarks, Services, Collectibles …) to fold it away or open it again; Cairn remembers which are folded.
- Click a category in the sidebar to show or hide it. The bar under it shows found / total. When a category has an expected total, the total counts markers not yet placed.
- **Search** (under the game picker, or press **/**) finds any checklist entry or map marker by name, or by your note, and opens it. Entries behind your reveal level aren't searched.
- **Add a note** under any checklist entry or in a marker's popup to keep your own notes ("came back at night", "need a better bow"). Notes belong to your profile, show up in search, the CSV export and backups, and are kept when you reset progress.
- **History** opens with a chart of how many entries were done over time, for everything or one checklist or category (pick it above the chart). Hover or tap it for the count on a date.
- **Install as an app:** on a phone or desktop browser that offers it, **Install Cairn as an app** at the bottom of the sidebar (or the browser's own Install / Add to Home Screen; on an iPhone, Share > Add to Home Screen) puts Cairn on your home screen in its own window. It needs Cairn served over HTTPS. Your progress always comes live from the server; only the page itself is kept for when the server can't be reached.
- **«** at the top left of the sidebar hides it, so the map or checklist fills the window; **»** in the same corner brings it back. On a wide screen Cairn remembers which you chose.
- **History** (next to Map and Checklist) lists everything done in the mode, newest first, grouped by day, with when it was ticked and whether Steam or a save file did it. Steam ticks are dated when the achievement was unlocked, and Red Dead Redemption 2 save ticks when the save was made; a later sync or import moves an earlier tick back to that date if it's earlier. (RDR2 saves also time each mission, but on the game's own clock, not a real date.) Click an entry to open it. Unticking an entry removes it from the list.
- Games with more than one map show a **Map** picker.
- **Steam sync:** enter your SteamID64 in the sidebar's Steam panel and press **Sync now**, or let it run in the background. Unlocked achievements are ticked in the Achievements checklist, and hidden achievements stay hidden until you unlock them. Sync never unticks anything, and if you untick something it stays unticked. Your Steam profile's game details must be public.
- Modes with checklists (such as story missions) have a **Checklist** view: tick entries off by section. Sections and entries past your **Revealed up to** level stay hidden, so you don't see story spoilers. Completing an entry reveals up to its level automatically.
- In **Edit mode** (needs `CAIRN_EDITING=1`), click the map to add a marker to the map being shown. Click a marker to edit, move or delete it.

## Map tiles

The RDR2 packs load Rockstar's own web map tiles from `s.rsg.sc` in your browser. The tiles are not stored in this repo.

**Dark and Black RDR2 map styles (personal use).** RDOMap offers a download of community-made map tiles: Dark by TDLCTV and Black by AdamNortonUK, with no licence stated. For your own server only, this downloads that archive (120 MB) and copies those two styles into your data volume, then **Map style** under the map controls offers them:

```bash
docker exec cairn python tools/add_rdomap_styles.py /data/packs --cache /tmp/rdomap-cache
```

(`cairn` is your container's name; from a checkout instead, `uv run python tools/add_rdomap_styles.py /path/to/cairn-data/packs`.) Restart Cairn afterwards and delete `/tmp/rdomap-cache` in the container if you need the space. The tiles and `rdr2/map-styles.yaml` stay in your data volume; pack upgrades leave them alone. Never commit or publish them.

Add `--detailed` to also copy the archive's **Detailed** tiles. Those are rdr2map.com's (MapGenie), whose terms don't allow reuse, so this is your own call, for your own server only; the style is credited to rdr2map.com on the map. Running the tool again without `--detailed` removes them.

**Sharp GTA VI map.** The GTA VI map is one overview image, about 7 m to a pixel, so it blurs when you zoom in. The GTA Wiki also hosts the same map (gtadb.org's, CC BY 4.0) as detailed tiles. This downloads them (21 MB) and builds a tile pyramid in your data volume (about 47 MB, under two minutes), and the map then shows a **Detailed** style by default (**Map style** switches back to the image):

```bash
docker exec cairn pip install pillow
```

```bash
docker exec cairn python tools/add_gtadb_map.py /data/packs
```

(From a checkout instead, `uv run tools/add_gtadb_map.py /path/to/cairn-data/packs`, which installs Pillow for the run.) Restart Cairn afterwards. The tiles and `gta6/map-styles.yaml` stay in your data volume and pack upgrades leave them alone; don't commit them. Pillow installed with `pip` lasts until the container is recreated, which is fine: you only need it while the tool runs.

From some networks the wiki's image server answers with a Cloudflare browser check (the tool stops with a 403). Then get a zip of the wiki's `GTA6_map_z6_*.webp` tiles from a machine that can download them, put it in your data volume and add `--zip /data/gtadb-tiles.zip`.

**Baldur's Gate 3 maps.** The four region maps are Larian's game textures, hosted by bg3.wiki, so the repo and image have none. This downloads them into your data volume (about 4 MB, under 20 seconds), for your own personal use; restart Cairn afterwards. It checks bg3.wiki's robots.txt first, waits between requests and stops at a bot check instead of working round it (then download the images from the wiki's file pages by hand into `packs/bg3/assets/bg3-wiki/`):

```bash
docker exec cairn python tools/add_bg3_maps.py /data/packs
```

(Inside the container, `python tools/add_bg3_maps.py /data/packs`; it needs no extra packages. From a checkout instead, `uv run python tools/add_bg3_maps.py /path/to/cairn-data/packs`.) The tool is in images built after it was added, so pull the latest image first. Then restart Cairn.

The textures are small (the Wilderness is 1438 px wide), so zoomed in they go blocky, and the maps stop at 4x. For a cleaner look add `--sharp` (needs Pillow, which lasts until the container is recreated; about 12 MB more, under a minute). It scales each texture up 2x and 4x with a Lanczos filter and a light sharpen and shows that as a "Sharp" map style, with the plain image still in the style picker. It adds no detail the texture lacks. `--sharp-only` builds it from the images you already have:

```bash
docker exec cairn pip install pillow
docker exec cairn python tools/add_bg3_maps.py /data/packs --sharp
```

**Your own map tiles.** Any tile pyramid you place under `packs/bg3/assets/` can be listed as another style in `packs/bg3/map-styles.yaml`, a file that is yours alone (gitignored, never shipped, never replaced by an upgrade). The tiles must be cut to the map image's own pixel grid: zoom 0 is the image's size (1438 x 1222 for the Wilderness), and tile x,y at zoom z covers pixels 256x/2^z to 256(x+1)/2^z, so a pyramid from another source has to be re-cut to fit. For example:

```yaml
wilderness:
  - id: detailed
    name: Detailed
    default: true
    tiles: {url: my-tiles/wilderness/{z}/{x}_{y}.webp, max_zoom: 3}
```

Cairn does not fetch tiles from MapGenie: its robots.txt prohibits automated retrieval, so anything from there is something you add by hand.

## Development

```bash
uv run --group dev pytest
```

Re-import the Online data from a fresh jeanropke checkout:

```bash
git clone --depth 1 https://github.com/jeanropke/RDR2CollectorsMap.git /tmp/jr
```

```bash
uv run python tools/import_jeanropke.py /tmp/jr packs
```

The importer overwrites `packs/rdr2/online/markers/` and `packs/rdr2/story/markers/settlements.yaml`.

Re-import the RDR2 story collectibles (see [docs/research/rdr2-story-collectibles.md](docs/research/rdr2-story-collectibles.md)):

```bash
git clone --depth 1 https://github.com/jeanropke/RDOMap.git /tmp/rdomap
```

```bash
git clone --depth 1 https://github.com/Z-eus/RDR2-Cigarette-Card-Location.git /tmp/cards
```

```bash
uv run python tools/import_rdr2_story_collectibles.py /tmp/rdomap /tmp/cards packs
```

Then add the descriptions (orchid species from RDOMap; the rest from the Red Dead Wiki, CC BY-SA: legendary animals and fish, rock carvings, dinosaur bones, dreamcatchers, cigarette cards, graves without names, towns, and Online fast travel and wild flowers). It edits files both importers write, so run it after `import_rdr2_story_collectibles.py` and `import_jeanropke.py`:

```bash
uv run python tools/import_rdr2_story_notes.py /tmp/rdomap packs
```

Regenerate the RDR2 achievement checklists (needs your own Steam API key):

```bash
curl -s 'https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/?appid=1174180&l=english&key=YOUR_KEY' > /tmp/schema.json
```

```bash
uv run python tools/import_steam_achievements.py /tmp/schema.json packs/rdr2/story --exclude-prefix "Red Dead Online:"
```

```bash
uv run python tools/import_steam_achievements.py /tmp/schema.json packs/rdr2/online --only-prefix "Red Dead Online:"
```

For Red Dead Redemption (app 2668510), the descriptions don't say which achievements belong to Undead Nightmare, so they are split by API name. The split follows the Red Dead Wiki's achievement table (see `docs/research/rdr1-missions.md`):

```bash
uv run python tools/import_steam_achievements.py /tmp/rdr1-schema.json packs/rdr1/story --exclude-names ACH42,ACH43,ACH44,ACH45,ACH46,ACH47,ACH48,ACH49,ACH50,ACH51
```

```bash
uv run python tools/import_steam_achievements.py /tmp/rdr1-schema.json packs/rdr1/undead-nightmare --only-names ACH42,ACH43,ACH44,ACH45,ACH46,ACH47,ACH48,ACH49,ACH50,ACH51
```

For Grand Theft Auto V Enhanced (app 3240220), Online achievements mostly start "GTA Online:", but the hidden heist ones have no description, so the split is by API name (see [docs/research/gta5-sources.md](docs/research/gta5-sources.md)). Steam calls the game "Charm", so pass its real name for the file header:

```bash
uv run python tools/import_steam_achievements.py /tmp/gta5-schema.json packs/gta5/story --game-name "Grand Theft Auto V Enhanced" --exclude-names ACH30,ACH31,ACH32,ACH33,ACH34,ACH35,ACH36,ACH38,ACH39,ACH40,ACH41,ACH43,ACH45,ACH46,ACH47,ACH48,ACH49,ACHH1,ACHH2,ACHH3,ACHH4,ACHH5,ACHH6,ACHH7,ACHH8,ACHH10,ACHGO1,ACHGO2,ACHGO3,ACHGO4,ACHGO5,ACHGO6,ACHGO7,ACHGO8
```

```bash
uv run python tools/import_steam_achievements.py /tmp/gta5-schema.json packs/gta5/online --game-name "Grand Theft Auto V Enhanced" --strip-prefix "GTA Online:" --only-names ACH30,ACH31,ACH32,ACH33,ACH34,ACH35,ACH36,ACH38,ACH39,ACH40,ACH41,ACH43,ACH45,ACH46,ACH47,ACH48,ACH49,ACHH1,ACHH2,ACHH3,ACHH4,ACHH5,ACHH6,ACHH7,ACHH8,ACHH10,ACHGO1,ACHGO2,ACHGO3,ACHGO4,ACHGO5,ACHGO6,ACHGO7,ACHGO8
```

Re-import the GTA V collectible checklists from the GTA Wiki's API (see [docs/research/gta5-sources.md](docs/research/gta5-sources.md)):

```bash
mkdir -p /tmp/gta5 && W='https://gta.fandom.com/api.php?action=parse&prop=wikitext|revid&format=json&redirects=1&page='
for p in Letter_Scraps/locations Spaceship_Parts/locations Stunt_Jumps_in_GTA_V Epsilon_Tract Nuclear_Waste/locations Submarine_Pieces/locations Peyote_Plants_in_GTA_V; do curl -s "${W}${p}" > "/tmp/gta5/$(echo "$p" | tr / _).json"; done
```

```bash
uv run python tools/import_gta5_collectibles.py /tmp/gta5 packs
```

Re-import the GTA V map pins from the GTA Wiki's interactive maps, after the collectible pages above (same folder):

```bash
W='https://gta.fandom.com/api.php?action=query&prop=revisions&rvprop=content|ids&rvslots=main&format=json&titles=Map:'
for m in 'GTA V: Letter Scraps' 'GTA V: Spaceship Parts' 'GTA V: Nuclear Waste' 'GTA V: Submarine Pieces' 'GTA V: Epsilon Tracts' 'GTA V: Under the Bridge' 'GTA V: Knife Flights' 'GTA V: Monkey Mosaics' 'GTA V: Convenience Store Robberies' 'GTA V & GTA Online: Unique Stunt Jumps'; do curl -s "${W}$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$m")" > "/tmp/gta5/map-$(echo "$m" | tr -cs 'A-Za-z0-9' - | tr A-Z a-z | sed 's/-$//').json"; done
```

```bash
uv run python tools/import_gta5_map_pins.py /tmp/gta5 packs
```

Re-import Michael's and Trevor's Strangers and Freaks from the GTA Wiki's API:

```bash
curl -s 'https://gta.fandom.com/api.php?action=parse&page=Strangers_and_Freaks&prop=wikitext|revid&format=json' > /tmp/gta5-strangers.json
```

```bash
uv run python tools/import_gta5_strangers.py /tmp/gta5-strangers.json packs
```

Re-import the GTA Online collectible checklists and map pins (fetch commands in the tool's docstring):

```bash
uv run python tools/import_gta5_online.py /tmp/gtao packs
```

Re-import the GTA VI checklists and pins from GTAVIMap's data (fetch commands in the tool's docstring):

```bash
uv run python tools/import_gta6_gtavimap.py /tmp/gta6 packs
```

Re-import the RDR2 story missions from the Red Dead Wiki's API (see [docs/research/rdr2-missions.md](docs/research/rdr2-missions.md)):

```bash
curl -s 'https://reddead.fandom.com/api.php?action=parse&page=Missions_in_Redemption_2&prop=wikitext|revid&format=json' > /tmp/missions.json
```

```bash
uv run python tools/import_rdr2_missions.py /tmp/missions.json packs
```

### Red Dead Redemption map (personal use only)

jeanropke's [RDRMap](https://jeanropke.github.io/RDRMap/) has RDR1 markers and map tiles but no licence, so Cairn does not ship them. With the author's permission you can build a map for your own server. The importer downloads his data and tiles and writes a complete `rdr1` pack (the bundled checklists plus a map and markers for Story and Undead Nightmare) into a folder you choose:

```bash
uv run --with pillow python tools/import_jeanropke_rdr1.py /path/to/cairn-data/packs --cache /tmp/rdrmap-cache
```

In the Docker container the tools are at `/app/tools` and the packs at `/data/packs`. Making the map images needs Pillow, which the image doesn't include: the first time, `docker exec cairn pip install pillow` first (it lasts until the container is recreated). Re-runs keep the images already there, so they don't need it (`--retile` downloads them again). Without Pillow the importer stops before changing anything:

```bash
docker exec cairn python tools/import_jeanropke_rdr1.py /data/packs --cache /tmp/rdrmap-cache
```

Point it at the `packs` folder of your data volume, or build elsewhere and copy the resulting `rdr1` folder over `packs/rdr1` there, then restart Cairn. Saved progress is in the database and is not affected. Do not commit or publish the output. `--tiles-zoom 13` gives a sharper (7152×5364) map (with `--retile` if you already have images); `--tiles-zoom 0` skips the tiles.

When a later Cairn update changes the bundled RDR1 pack, Cairn keeps your copy (and logs it as kept); re-run the importer to pick up the changes. The map it builds has icon pins when zoomed in and distances in "What's left near here" (one map pixel is one game metre); a map built before those were added gets them when you re-run it. Treasure pins and the Treasure Hunter challenge ranks share their save links, so one import ticks both.

Rebuild the RDR2 treasure-hunt checklist and its approximate pins (see `tools/import_rdr2_treasure.py`):

```bash
git clone --depth 1 https://github.com/jeanropke/RDOMap /tmp/RDOMap
```

```bash
uv run python tools/import_rdr2_treasure.py /tmp/RDOMap packs
```

Re-import the Stardew Valley checklists from the Stardew Valley Wiki's API (see [docs/research/stardew-sources.md](docs/research/stardew-sources.md)):

```bash
mkdir -p /tmp/sdv && for p in Bundles Artifacts Minerals Fish Cooking Crafting; do curl -s "https://stardewvalleywiki.com/mediawiki/api.php?action=parse&page=$p&prop=wikitext|revid&format=json" > /tmp/sdv/$p.json; done
```

```bash
uv run python tools/import_stardew.py /tmp/sdv packs
```

Re-import the Skyrim Special Edition checklists (achievements included: their Steam names follow UESP's table order, see the research notes) from UESP's API (see [docs/research/skyrim-sources.md](docs/research/skyrim-sources.md)); `--fetch` downloads about 470 pages, one a second:

```bash
uv run python tools/import_skyrim_uesp.py --fetch /tmp/uesp
```

```bash
uv run python tools/import_skyrim_uesp.py /tmp/uesp packs
```

Then rewrite the approximate pins; given the same UESP pages it also pins the skill book copies and the Shadowmarks:

```bash
uv run python tools/skyrim_pins.py packs /tmp/uesp
```

Re-import the Baldur's Gate 3 checklists from bg3.wiki's rendered pages (its robots.txt disallows the API, so the importer reads `/wiki/<Page>` slowly; see [docs/research/bg3-sources.md](docs/research/bg3-sources.md)):

```bash
uv run python tools/import_bg3_wiki.py --fetch /tmp/bg3
```

```bash
uv run python tools/import_bg3_wiki.py /tmp/bg3 packs
```

To make the achievements sync from Steam, fetch the game's schema with your own Steam API key (kept out of the repo) and add `--schema`; it matches each achievement by its display name:

```bash
uv run python tools/import_bg3_wiki.py /tmp/bg3 packs --schema schema.json
```

## Roadmap

1. ~~Pack format, jeanropke import, map view with filters, found toggling and progress~~
2. ~~Game level, optional and multiple maps, typed progress keys, pack format version~~
3. ~~Checklists with spoiler hiding; RDR2 story missions~~
4. ~~Steam achievement sync~~ (stat-based collectible counts pending: RDR2's stats are unnamed)
5. Link achievements to the items they guarantee (`implies`), and map RDR2's unnamed Steam stats to per-category counts once there is play data
6. More platforms (Xbox via OpenXBL, RetroAchievements; PSN unofficial) and more games (Stardew Valley and Skyrim Special Edition added)

## Licence and credits

RDR2 story mission list: adapted from the [Red Dead Wiki](https://reddead.fandom.com/wiki/Missions_in_Redemption_2), CC BY-SA; `packs/rdr2/story/checklists/story.yaml` is shared under the same licence. Story collectible positions: [jeanropke/RDOMap](https://github.com/jeanropke/RDOMap) (Unlicense) and [Z-eus/RDR2-Cigarette-Card-Location](https://github.com/Z-eus/RDR2-Cigarette-Card-Location) (Apache-2.0; licence text in `packs/rdr2/story/licenses/`). Online marker data: [jeanropke/RDR2CollectorsMap](https://github.com/jeanropke/RDR2CollectorsMap) and its [contributors](https://github.com/jeanropke/RDR2CollectorsMap/blob/master/CONTRIBUTORS.md), Unlicense. [Leaflet](https://leafletjs.com) 1.9.4 is bundled under its BSD 2-Clause licence (`web/vendor/leaflet/LICENSE`). Red Dead Redemption 2 and its map imagery belong to Rockstar Games. Cairn is not affiliated with Rockstar.

Stardew Valley checklists: adapted from the [Stardew Valley Wiki](https://stardewvalleywiki.com/), licensed [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/); `packs/stardew/main/checklists/` is shared under the same licence. That licence is **NonCommercial**: these files may not be used for commercial purposes, which the rest of Cairn has no such restriction on. Stardew Valley belongs to ConcernedApe. Cairn is not affiliated with ConcernedApe.

Baldur's Gate 3 checklists: adapted from the [Baldur's Gate 3 Wiki](https://bg3.wiki/), licensed [CC BY-SA 4.0 or CC BY-NC-SA 4.0](https://bg3.wiki/wiki/bg3wiki:Copyrights); `packs/bg3/main/checklists/` is shared under the same licences. Some wiki content is Larian's or Wizards of the Coast's, so only the wiki's own text is used, no images, and Cairn is non-commercial. The names and descriptions of the achievements belong to Larian Studios.

Skyrim Special Edition checklists: adapted from [UESP](https://en.uesp.net/) (the Unofficial Elder Scrolls Pages), licensed [CC BY-SA 2.5](https://creativecommons.org/licenses/by-sa/2.5/); `packs/skyrim/main/checklists/` is shared under the same licence, and each entry links to the UESP article it came from. Skyrim map: adapted from [Bart's map of Skyrim](https://en.uesp.net/wiki/File:SR-map-Skyrim_DE.svg) on UESP, CC BY-SA 2.5, with its labels translated into English; the Solstheim sketch beside it is drawn for Cairn from UESP's place descriptions; `packs/skyrim/assets/maps/` is shared under the same licence. No other UESP images are used. The Elder Scrolls V: Skyrim belongs to Bethesda Softworks. Cairn is not affiliated with Bethesda or UESP.
