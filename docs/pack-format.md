# Pack format

A pack is a directory under `packs/` whose name is the pack id.

```
packs/<pack-id>/
  pack.yaml                  game metadata, map, categories
  markers/<category-id>.yaml markers for one category
```

Packs are validated at startup. A broken pack stops the app with a list of every problem found, rather than loading partly.

## pack.yaml

```yaml
id: rdr2                       # must match the directory name; [a-z0-9][a-z0-9_-]*
game: Red Dead Redemption 2
mode: Story                    # optional; shown next to the game name
platforms:                     # optional; used by future sync adapters
  steam: {app_id: 1174180}

map:
  tiles:
    url: https://.../{z}/{x}/{y}.jpg   # Leaflet tile URL template
    attribution: ...                    # HTML shown on the map
    bounds: [[-144, 0], [0, 176]]       # optional; area that has tiles
  min_zoom: 2
  max_zoom: 7
  bounds: [[-160, -120], [25, 250]]     # pan limit, and where markers may be placed
  center: [-70, 111.75]
  zoom: 3

sources:                       # optional; shown in the UI footer
  - {name: ..., url: ..., licence: ...}

variant:                       # optional; a dimension markers can belong to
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

The map uses Leaflet's `CRS.Simple`: positions are `[lat, lng]` in the tile pyramid's own units, not real-world coordinates.

## markers/<category-id>.yaml

```yaml
- id: bone-near-rhodes        # unique within the category
  name: Bone near Rhodes
  pos: [-53.75, 98.125]       # [lat, lng]
  notes: On the ridge.        # optional
  links: [https://...]        # optional
  variant: "1"                # optional; must be one of the pack's variant values
```

A marker's **key** is `<category-id>/<id>`, such as `dinosaur_bones/bone-near-rhodes`. Progress is stored against keys, so renaming a marker id or moving it to another category loses its found state.

Edits made in the app rewrite the whole category file, and comments in it are not kept.

## Progress

Progress is the set of found marker keys per profile and pack, in SQLite. Totals are always computed from the pack:

- category total = max(markers placed, `expected_total`)
- only `tracked` categories count
- found keys whose marker has been removed are ignored but kept, so a marker restored with the same key gets its state back.
