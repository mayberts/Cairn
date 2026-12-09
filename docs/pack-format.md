# Pack format (format 1)

A **game pack** is a directory under `packs/` named after the game id. It holds one or more **modes**, which are what progress is tracked against.

```
packs/<game-id>/
  game.yaml                        format version, name, platforms, sources, maps
  assets/                          optional files the UI can load, such as map images
  <mode-id>/
    mode.yaml                      categories and options for this mode
    markers/<category-id>.yaml     markers in one category
    checklists/<checklist-id>.yaml one checklist, such as story missions
```

A mode needs marker categories, checklists, or both.

Ids match `[a-z0-9][a-z0-9_-]*` and must equal their directory names. Packs are validated at startup. A broken pack stops the app with a list of every problem found, rather than loading partly.

## game.yaml

```yaml
format: 1                      # required; Cairn refuses formats it does not know
id: rdr2
name: Red Dead Redemption 2
platforms:                     # optional; used by sync adapters
  steam: {app_id: 1174180}
  save: {format: rdr1}         # optional; this game's save files can be imported (formats: cairn/saves.py)
sources:                       # optional; shown in the UI footer
  - {name: ..., url: ..., licence: ...}

theme:                         # optional; the game's colours in Cairn (all #rrggbb, any subset)
  bg: "#131011"                # page background (keep it dark: the UI's other colours assume so)
  panel: "#1d1718"             # sidebar and cards
  panel_2: "#2a2122"           # inputs and buttons
  border: "#3e3132"
  text: "#ede6df"
  muted: "#a89c94"             # secondary text
  accent: "#e05a4e"            # highlights; also used as text, so keep it >= 4.5:1 on panel
  on_accent: "#1b1b1b"         # text on accent-coloured buttons and tabs
maps:                          # optional; a game with no maps is checklist-only
  - id: world
    name: World
    tiles:                     # a tile pyramid ...
      url: https://.../{z}/{x}/{y}.jpg
      attribution: ...         # HTML shown on the map
      bounds: [[-144, 0], [0, 176]]   # optional; the area that has tiles
    bounds: [[-160, -120], [25, 250]] # required for tiles: pan limit and where markers may go
    center: [-70, 111.75]             # required for tiles
    zoom: 3
    min_zoom: 2
    max_zoom: 7
    metres_per_unit: 64.43     # optional: how far one map unit is in the game world; "What's left
                               # near here" then gives distances in metres, not just directions
    styles:                    # optional: other looks for the same map, picked under the map
      - id: sepia              # controls ("Default" is the tiles above)
        name: Sepia
        background: "#2b2419"  # optional: shown where there are no tiles
        default: true          # optional: shown until the browser picks another (one style at most)
        tiles:
          url: https://.../sepia/{z}/{x}/{y}.png   # or a path inside assets/
          attribution: ...
          max_zoom: 6          # optional: the deepest zoom with tiles; closer, they're scaled up

  - id: farm
    name: Farm
    image:                     # ... or one image
      url: maps/farm.png       # a path inside assets/, or an http(s) URL
      width: 1280
      height: 1040
    # bounds and center come from the image size; zoom defaults to 0, min -3, max 3
    # styles: an image map can have styles too: each is a tile pyramid over the image's pixels
    # (zoom 0 is the image's own size; tile x, y at zoom z covers pixels 256x/2^z to 256(x+1)/2^z).
    # It's drawn over the image from zoom 0 in, and the picker's first choice, "Image", hides it.
```

A game with a Steam app id (`platforms.steam.app_id`) also shows its Steam logo under the game
picker and its library banner at the top of the Checklist and History views. The browser loads
both from Steam's CDN (`cdn.cloudflare.steamstatic.com/steam/apps/<id>/logo.png` and
`library_hero.jpg`); nothing is stored. If they don't load, the page just has the colours.

Positions use Leaflet's `CRS.Simple` and are written `[lat, lng]` in the map's own units, not real-world coordinates.

- **Tile maps:** the tile pyramid's units. For RDR2 these match jeanropke's data.
- **Image maps:** pixels with the origin at the image's top-left corner, written `[-y, x]`. The image spans `[[-height, 0], [0, width]]`.

### map-styles.yaml (local only)

A game folder in a server's data volume can also hold `map-styles.yaml`: more styles for its maps, for tiles that are fine to use at home but not to publish. Pack upgrades never ship or replace it, and a mistake in it is logged and skipped rather than stopping the game from loading. It maps a map id to a list of styles in the format above:

```yaml
world:
  - id: dark
    name: Dark
    background: "#3d3d3d"
    tiles: {url: "rdomap/darkmode/{z}/{x}_{y}.webp", attribution: "..."}
```

A local style marked `default: true` takes over from a pack's default. `tools/add_rdomap_styles.py` writes one for RDR2, and `tools/add_gtadb_map.py` one for GTA VI. Never commit these files (`.gitignore` covers `packs/*/map-styles.yaml`, `packs/*/assets/rdomap/` and `packs/*/assets/gtadb/`).

Image files for commercial games are usually copyrighted. Leave them out of the repo: add them to `assets/` in your own data volume, or point at a URL you are allowed to use.

## mode.yaml

```yaml
id: story
name: Story
maps: [world]                  # optional; which game maps this mode uses, in order. Default: all
previous_ids: [rdr2]           # optional; old ids whose saved progress moves to this mode

variant:                       # optional; one dimension markers can belong to
  label: Cycle
  values: [1, 2, 3, 4, 5, 6]

spoilers:                      # optional; ordered levels checklist entries can be hidden behind
  label: Chapter
  levels:
    - {id: ch1, name: Chapter 1}   # names are shown while a level is still hidden,
    - {id: ch2, name: Chapter 2}   # so keep them spoiler-free

categories:
  - id: dinosaur_bones
    name: Dinosaur bones
    group: Collectibles        # sidebar heading
    colour: "#e0c068"
    tracked: true              # false = landmark: shown, not counted, not markable
    expected_total: 30         # optional; counts markers not yet placed
    description: ""            # optional; shown in the category's marker popups
    shown: true                # optional; false starts the layer hidden on the map
    icon: bone                 # optional; the map pin's icon, a name from web/icons.js
```

Zoomed in (from two levels short of the map's closest zoom), markers are map pins in the category's colour with its icon, pointing at the spot; further out they are dots. A category without an `icon` gets pins with a plain dot. The icons are generic line drawings (`web/icons.js`: bag, bone, card, chest, fish, …); add a new one there, and a test checks every icon a pack names exists.

## markers/<category-id>.yaml

```yaml
- id: bone-near-rhodes        # unique within the category
  name: Bone near Rhodes
  map: world                  # optional; defaults to the mode's first map
  pos: [-53.75, 98.125]       # [lat, lng]; must be inside the map's bounds
  notes: On the ridge.        # optional
  links: [https://...]        # optional
  variant: "1"                # optional; one of the mode's variant values
  save: found:bone_02         # optional; save-file fact that marks this marker done (see below)
  item: a-game-at-dinner      # optional; in a category a checklist owns, the entry this pin is
```

Edits made in the app rewrite the whole category file, and comments in it are not kept.

## checklists/<checklist-id>.yaml

```yaml
name: Story missions
group: Story                   # sidebar heading; default "Checklists"
order: 10                      # optional; lists show by order (default 100), then id
markers: treasure              # optional; a category (tracked: false) whose pins are this list's items
previous_ids: [compendium]     # optional; old checklist ids whose saved progress moves here
sections:
  - id: ch2                    # unique within the checklist
    name: "Chapter 2: Horseshoe Overlook"   # hidden while the section's level is hidden
    spoiler: ch2               # optional; a level id from mode.yaml
    items:
      - id: who-is-not-without-sin   # unique within the whole checklist
        name: Who Is Not Without Sin
        spoiler: ch3           # optional; overrides the section's level
        notes: ...             # optional
        links: [https://...]   # optional
        steam: Achievement12   # optional; Steam achievement API name that marks this done when synced
        save: mission:12       # optional; save-file fact that marks this done when a save is imported
        implies: [check:story/x, marker:graves/grave-01]   # optional; items (entries or markers) certainly done once this is
        secret: true           # optional; like a hidden achievement, name and notes stay hidden until done
        needs: {of: checklist:animals, count: 50}   # optional; done once 50 of that list's entries are
```

`tools/import_steam_achievements.py` generates an achievements checklist from Steam's achievement list.

Sections and entries without a spoiler level are always shown.

**Entries done by a count** (`needs`), for goals such as "discover any 50 animal species".
`of` names what is counted: `checklist:<id>` (every entry of that checklist), `category:<id>`
(every marker of a tracked category) or a list of item keys. `count` is how many must be done;
left out, it is all of them. The entry is done while the count is met, worked out each time and
never stored, so unticking something it counts can untick it again. The player can still tick it
by hand, for when the game counts something Cairn hasn't. An entry can't count itself or another
entry with `needs`.


**A checklist that owns a marker category** (`markers: <category id>`). Use it when the map pins
only approximate a list of steps, such as RDR2's treasure hunts, where some steps have no position.
A pin whose id equals an item id is that item: it shows as found when the item is done, and marking
it found ticks the item. A pin with `item: <item id>` is that item instead, so several pins can be
one entry, such as a Skyrim skill book with copies in several places: any copy's pin ticks the book.
`item:` must name an entry of the owning checklist, and like `save:` it belongs to the pack, so an
update brings it to a player's edited copies of the bundled markers. The sidebar shows one row, in the category's group, with the checklist's
count and the category's colour; clicking the row shows or hides the pins. The category must be
`tracked: false`, so nothing is counted twice.

**Renaming or splitting a checklist** (`previous_ids`). Saved progress is keyed
`check:<checklist>/<item>`. List the old checklist id in `previous_ids` and, on start, Cairn
moves every profile's done marks, unticks and notes from `check:<old>/<item>` to the item of the
same id in this checklist (a restored backup is moved the same way). Several checklists may name
the same old id, so one checklist can be split into many. An old id may not still be a checklist
of the mode. Pack upgrades remove a bundled file the new bundle no longer has, unless the user
changed it.

**Where to find each entry** (`checklists/<checklist-id>.locations.json`, optional). A JSON
object of item id to a list of `[lat, lng]` points on the mode's default map:

```json
{"nine-banded-armadillo": [[-81.2, 37.5], [-80.9, 38.1]]}
```

Each entry with points gets a "Show where to find it on the map" link that draws them (served one
entry at a time by `GET .../locations/<checklist>/<item>`). Unknown item ids are a pack error.

## Spoiler hiding

Each profile has a **reveal level** per mode, which starts at the first level. Sections and entries whose level comes after it are hidden in the UI: a hidden section shows only its level name and entry count, and a hidden entry shows only "Hidden until <level>".

- Marking an entry done raises the reveal level to that entry's level, since the player has reached it. It never lowers it.
- The player can raise or lower it from the sidebar. Raising it asks for confirmation first.
- Hiding happens in the UI. The API returns every name, so this is protection against accidental spoilers, not secrecy.

## Sync sources (Steam)

A mode can sync when its game has `platforms.steam.app_id` and at least one checklist entry has `steam:`. A sync reads the player's unlocked achievements and marks done each linked entry, plus everything in its `implies`. The rules:

- A sync only ever marks items done. It never unticks anything.
- If the player unticks an item, syncs leave that item alone until the player ticks it again.
- Items marked by a sync are recorded with their source and shown with a "Steam" tag.
- Completing an entry through a sync raises the reveal level, just as ticking it by hand does.

Only add an `implies` link when the achievement guarantees the other item is done.

## Item keys and progress

Progress is the set of done **item keys** per profile, game and mode, stored in SQLite. Every key starts with its item type:

| Item type | Key |
|-----------|-----|
| Marker | `marker:<category-id>/<marker-id>` |
| Checklist entry | `check:<checklist-id>/<item-id>` |
 Renaming a marker id, or moving a marker to another category, changes its key and loses its done state. Renaming a mode keeps progress if the old id is listed in `previous_ids`.

Totals are always computed from the pack:

- category total = max(markers placed, `expected_total`)
- only `tracked` categories count; every checklist entry counts
- done keys whose item has been removed are ignored but kept, so an item restored under the same key gets its state back.

## Upgrading from the first release (no format version)

Packs from the first release had `pack.yaml` at the top level and no game level. At startup Cairn:

1. moves each one to `packs/.legacy/<id>/`;
2. seeds the bundled packs (Docker image);
3. merges any markers from the old pack that the new mode lacks (for example ones placed in the app) into the mode whose `previous_ids` lists the old pack id, then renames the old folder to `<id>.merged`;
4. copies saved progress to the new keys, keeping the old table as `found_v0`.

## Sync sources (save files)

A game with `platforms.save.format` can import progress from the player's save file. The format's reader (`cairn/saves.py`) turns the file into facts such as `mission:12`, and each checklist entry or marker whose `save:` matches a fact is marked done (a checklist entry together with its `implies`). The rules are the same as for Steam sync: it only adds marks, and it skips anything the player unticked. Formats that need a key read it from the server's environment (`CAIRN_RDR1_SAVE_KEY` for `rdr1`, `CAIRN_RDR2_SAVE_KEY` for `rdr2`). The `rdr2` format stores names only as hashes, so its facts are written with the game's own names (`mission:wnt1`, `found:bone_02`) and hashed when compared; `found:0x91377ff2` gives a hash directly where the name isn't known. A fact can tick one checklist entry and one marker (the same thing, listed and on the map, such as a treasure hunt rank and its pin), but not two entries or two markers. Save links on markers belong to the pack: when a player has edited a marker file, an update still brings the bundled `save:` links to their copies of the bundled markers. Without it, the UI says that import is not set up.
