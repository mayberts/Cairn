# Stardew Valley data sources

Checked 2026-11-30.

## Stardew Valley Wiki (used)

- https://stardewvalleywiki.com/, the official wiki (linked from the game's site).
- Licence: the MediaWiki API (`action=query&meta=siteinfo&siprop=rightsinfo`) reports
  "Creative Commons Attribution-NonCommercial-ShareAlike" (CC BY-NC-SA 3.0).
- So Cairn's generated checklists must credit the wiki, be shared under the same licence, and
  **not be used commercially**. Cairn is a free self-hosted app, which fits; anyone selling or
  bundling it commercially would need to drop `packs/stardew/main/checklists/` or get permission.
- Pages and revisions used for the first import: Bundles (195448), Artifacts (186104),
  Minerals (195651), Fish (195502), Cooking (195432), Crafting (195392).
- Fetched with the parse API (`action=parse&prop=wikitext|revid`), one request per page;
  `tools/import_stardew.py` parses the wikitext tables.

What was taken:

| Checklist | Source | Notes |
| --- | --- | --- |
| Community Center bundles | Bundles, "Standard Bundles" only | One section per bundle, named "Room: Bundle". "(any N of M)" when the bundle has fewer slots than options. Remixed bundles are left out. |
| Museum | Artifacts, Minerals | 42 artifacts plus foraged minerals, gems and geode minerals: the 95 donatable items. |
| Fish | Fish | Fishing pole, Night Market, Legendary, Legendary II and crab pot fish, with location, season, time and weather. |
| Cooking | Cooking | The 81 recipes. |
| Crafting | Crafting | 143 recipes in the wiki's groups, with the recipe source. |

## Not used

- Map images: the wiki's location maps are the game's own artwork (ConcernedApe), so no map
  is shipped. Stardew's collectibles are mostly not position-based anyway.

## Steam achievements (used)

49 achievements (2 hidden) from Steam's `GetSchemaForGame` for app 413150, generated with
`tools/import_steam_achievements.py packs/stardew/main` (no filter: the game has one mode). API
names are mostly bare numbers (`a0`, `1`, ... `44`), so their item ids are too.

Save links use object ids from the Modding:Objects page, revision 130790 (same licence; ids are facts about the game). See [stardew-save-format.md](stardew-save-format.md).
