# Stardew Valley save format (what Cairn reads)

A save is a folder `Saves/<Name>_<id>/` with two files: `SaveGameInfo` (the
farmer only, for the load menu) and `<Name>_<id>`, the whole game as XML
written by .NET's `XmlSerializer`. No encryption or compression. Cairn reads
the second file (`stardew_facts` in `cairn/saves.py`) and refuses
`SaveGameInfo` with a message naming the right file.

Serialized dictionaries look like
`<item><key><string>K</string></key><value><int>V</int></value></item>`
(the key and value element names follow their types).

| Fact | Where in the save | Notes |
|---|---|---|
| `fish:<id>` | `SaveGame/player/fishCaught/item` key | Object id. 1.6 writes qualified ids (`(O)128`); the `(O)` is dropped. |
| `shipped:<id>` | `player/basicShipped/item` key, value > 0 | The Collections tab's Items Shipped. Flavoured items (wine, jelly, roe) count under their base object, which is how the tab counts them too. |
| `cooked:<id>` | `player/recipesCooked/item` key | Object id of the dish. |
| `crafted:<name>` | `player/craftingRecipes/item`, value > 0 | Key is the recipe name; value is times crafted (0 = learned, never crafted). Names compared loosely (`stardew_norm`: lower case, letters and digits only). |
| `museum:<id>` | `locations/GameLocation[@xsi:type="LibraryMuseum"]/museumPieces/item` value | Value is the object id; the key is the tile. |
| `bundle:<bundle>:<id>` | `SaveGame/bundleData` and `GameLocation[@xsi:type="CommunityCenter"]/bundles` | See below. |

## Bundles

`bundleData` maps `"<Room>/<index>"` to `"<name>/<reward>/<id count quality ...>/<colour>/..."`,
so field 2 lists ingredients three numbers at a time. The Community Center's
`bundles` maps the same index to an `ArrayOfBoolean`, one per ingredient, true
when it is in. The bundle's name (e.g. `Construction`, `Blacksmith's`,
`2,500g`) identifies it, so remixed bundles, which reuse indexes with other
names, don't match the standard checklist. Vault bundles ask for id `-1`
(gold), so their fact is `bundle:g2500:-1`. When a bundle asks for the same
item twice (Construction: Wood ×99 twice), the second is `<id>#2`.

## Object ids in the pack

`tools/import_stardew.py` links checklist entries by name to object ids from
revision 130790 of the wiki's Modding:Objects page, the last that lists the
pre-1.6 `ObjectInformation` table (CC BY-NC-SA 3.0; ids are facts about the
game). Names the table shares or spells differently are fixed in
`OBJECT_NAMES` (Strange Doll 126 green / 127 yellow, brown eggs, L. Goat Milk,
Stone 390). 1.6 items have string ids that table doesn't have; Goby and Moss
Soup are unlinked until a real save confirms their ids, and so are ten items in the
shipping collection: Smoked Fish, Moss, Mystic Syrup, Raisins, Dried Fruit, Dried
Mushrooms, Carrot, Summer Squash, Broccoli and Powdermelon.

The shipping checklist comes from the wiki's `Template:Collections Items Shipped`, whose
"Page One/Two/Three" tables list the tab in the game's order (154 entries). The eggs it
names by colour are fixed in `SHIPPED_NAMES` (174, 176, 180, 182).

**Checked against a real save (1.6.15, 2026-12-03).** The reader read it whole, and the
SaveGameInfo next to it was refused with the right message. What it showed:

- 1.6 objects have text ids, the name without spaces: `Moss`, `Carrot`, `SummerSquash`,
  `Broccoli`, `Powdermelon` in `basicShipped`, `(O)SeaJelly` and the other jellies in
  `fishCaught`. Goby, Moss Soup, Mystic Syrup, Raisins, Smoked Fish, Dried Fruit and Dried
  Mushrooms are linked by the same rule but weren't in that save.
- Crafting recipe keys are the wiki's names: `Wild Seeds (Sp)`, not `Spring Seeds`.
- The Pantry's Quality Crops bundle (gold Parsnip, Melon, Pumpkin, Corn; any 3 of 4) was missing
  from the checklist: the wiki writes its ingredients with `{{Quality|…}}`, not `{{Name|…}}`.
- Facts with no checklist entry, as expected: seaweed and algae in `fishCaught`, fish and a book
  in `basicShipped` (the shipping tab leaves fish to the fish tab), and the three jellies, which
  the wiki's Fish page doesn't list.

Earlier note, before that save: the layout comes from the game's
serialized `SaveGame`/`Farmer` classes as documented on the wiki's modding pages.
