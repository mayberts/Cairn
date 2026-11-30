# Pack format (format 1)

A **game pack** is a directory under `packs/` named after the game id. It holds one or more **modes**, which are what progress is tracked against.

```
packs/<game-id>/
  game.yaml                        format version, name, platforms, sources, maps
  assets/                          optional files the UI can load, such as map images
  <mode-id>/
    mode.yaml                      categories and options for this mode
    markers/<category-id>.yaml     markers in one category
```

Ids match `[a-z0-9][a-z0-9_-]*` and must equal their directory names. Packs are validated at startup. A broken pack stops the app with a list of every problem found, rather than loading partly.

## game.yaml

```yaml
format: 1                      # required; Cairn refuses formats it does not know
id: rdr2
name: Red Dead Redemption 2
platforms:                     # optional; used by sync adapters
  steam: {app_id: 1174180}
sources:                       # optional; shown in the UI footer
  - {name: ..., url: ..., licence: ...}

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

  - id: farm
    name: Farm
    image:                     # ... or one image
      url: maps/farm.png       # a path inside assets/, or an http(s) URL
      width: 1280
      height: 1040
    # bounds and center come from the image size; zoom defaults to 0, min -3, max 3
```

Positions use Leaflet's `CRS.Simple` and are written `[lat, lng]` in the map's own units, not real-world coordinates.

- **Tile maps:** the tile pyramid's units. For RDR2 these match jeanropke's data.
- **Image maps:** pixels with the origin at the image's top-left corner, written `[-y, x]`. The image spans `[[-height, 0], [0, width]]`.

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

categories:
  - id: dinosaur_bones
    name: Dinosaur bones
    group: Collectibles        # sidebar heading
    colour: "#e0c068"
    tracked: true              # false = landmark: shown, not counted, not markable
    expected_total: 30         # optional; counts markers not yet placed
    description: ""
```

## markers/<category-id>.yaml

```yaml
- id: bone-near-rhodes        # unique within the category
  name: Bone near Rhodes
  map: world                  # optional; defaults to the mode's first map
  pos: [-53.75, 98.125]       # [lat, lng]; must be inside the map's bounds
  notes: On the ridge.        # optional
  links: [https://...]        # optional
  variant: "1"                # optional; one of the mode's variant values
```

Edits made in the app rewrite the whole category file, and comments in it are not kept.

## Item keys and progress

Progress is the set of done **item keys** per profile, game and mode, stored in SQLite. Every key starts with its item type:

| Item type | Key |
|-----------|-----|
| Marker | `marker:<category-id>/<marker-id>` |

Checklist items will add their own prefix. Renaming a marker id, or moving a marker to another category, changes its key and loses its done state. Renaming a mode keeps progress if the old id is listed in `previous_ids`.

Totals are always computed from the pack:

- category total = max(markers placed, `expected_total`)
- only `tracked` categories count
- done keys whose item has been removed are ignored but kept, so an item restored under the same key gets its state back.

## Upgrading from the first release (no format version)

Packs from the first release had `pack.yaml` at the top level and no game level. At startup Cairn:

1. moves each one to `packs/.legacy/<id>/`;
2. seeds the bundled packs (Docker image);
3. merges any markers from the old pack that the new mode lacks (for example ones placed in the app) into the mode whose `previous_ids` lists the old pack id, then renames the old folder to `<id>.merged`;
4. copies saved progress to the new keys, keeping the old table as `found_v0`.
