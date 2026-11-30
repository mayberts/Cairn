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
| **Checklist item** *(planned)* | A trackable entry with no map position, such as a quest or chapter. |
| **Spoiler level** *(planned)* | How far into a story an item reveals, so it can be hidden until reached. |
