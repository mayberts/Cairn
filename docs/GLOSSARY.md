# Glossary

| Term | Meaning |
|------|---------|
| **Game pack** | A game's data directory, `packs/<game>/`: `game.yaml`, optional `assets/`, and one or more modes. |
| **Game** | A title Cairn tracks, such as Red Dead Redemption 2. Owns platform ids, sources and maps. |
| **Mode** | A separately tracked part of a game with its own categories and progress, such as RDR2 Story and RDR2 Online. A game with no modes of its own has one. |
| **Map** | A zoomable surface markers sit on: a tile pyramid or a single image. A game has zero or more. |
| **Category** | A group of items within a mode, such as dinosaur bones. Tracked categories count towards progress; untracked ones are landmarks. |
| **Expected total** | How many items a category has in the game, used as its total before every item is placed. |
| **Marker** | An item with a position on a map. |
| **Landmark** | A marker in an untracked category: shown for orientation, never marked done. |
| **Variant** | An optional single dimension a mode's markers belong to, such as RDR2 Online's daily collector cycle. |
| **Item key** | The id progress is stored under, prefixed by item type, such as `marker:dinosaur_bones/bone-near-rhodes`. |
| **Done** | An item the player has completed. Markers show this as "found". |
| **Profile** | Whose progress it is. Defaults to `default`; one per player or playthrough. |
| **Previous id** | An old mode or pack id whose saved progress moves to a mode. |
| **Checklist** | An ordered list of things to complete, split into sections, such as story missions by chapter or bundles by room. |
| **Section** | A heading inside a checklist that groups entries, such as a chapter. |
| **Checklist entry** | A trackable item with no map position, such as a mission. Key: `check:<checklist>/<id>`. |
| **Needs** | A checklist entry's count of other items ("any 50 animal species"): the entry is done while that many are, or when ticked by hand. Worked out, never stored. |
| **Spoiler level** | One step in a mode's ordered progression, such as a chapter. Sections and entries can be hidden until it is reached. |
| **Player note** | Free text a profile adds to an item ("came back at night"), stored per profile with progress and kept by Reset. Not the pack's own `notes` field, which every player sees. |
| **Reveal level** | The furthest spoiler level a profile has chosen to see, or reached by completing an entry. |
