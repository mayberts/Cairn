# Baldur's Gate 3 data sources

Checked 2026-12-10.

## Baldur's Gate 3 Wiki, bg3.wiki (used)

- https://bg3.wiki/, the community fan wiki (not Fandom's).
- Licence (https://bg3.wiki/wiki/bg3wiki:Copyrights): content is dual-licensed CC BY-SA 4.0 and
  CC BY-NC-SA 4.0. What was published before 2024-07-20 is CC BY-NC-SA 4.0 only, until past
  contributors consent to the dual licence. Some content is Larian's or Wizards of the Coast's
  and is not under a licence that allows commercial use, and the Larian and Wizards fan content
  policies may add limits.
- So Cairn's generated checklists credit the wiki and are shared under the same licences, take
  the wiki's text only (no images, no game art), and are **not for commercial use**. Cairn is a
  free self-hosted app, which fits; anyone selling or bundling it would need to drop
  `packs/bg3/main/checklists/` or get permission.
- **How it is fetched.** The wiki's robots.txt disallows `/w/api.php`, `/w/rest.php` and every
  `?action=` URL for all agents, so the importer does not use the MediaWiki API or `action=raw`.
  It reads the rendered pages at `/wiki/<Page>`, which robots.txt allows, one request every 3
  seconds with a plain descriptive User-Agent, and parses their tables with regular expressions
  (`tools/import_bg3_wiki.py --fetch`). (While checking the licence I called the API twice, for
  the rights text; nothing else was fetched that way and nothing from it is in the repo.)

Pages and revisions used: Achievements (440357).

| Checklist | Source | Notes |
| --- | --- | --- |
| Achievements | Achievements, its table | 54 entries (Name, Description, Hidden). Those marked hidden (29) are `secret: true`, so name and notes stay hidden until done; "Yes (GOG)" is hidden on GOG only, so Steam shows it. Footnote marks are dropped. |

## Maps (local only, never in the repo)

Searched widely on 2026-12-10 for a BG3 map that could be shipped. None has a licence that allows
it:

- **Larian's maps.** The full-world map exists only as a Digital Deluxe bonus image and a cloth map.
  The [BG3 Fan Content Terms](https://baldursgate3.game/modding-terms) (31 July 2025) cover fan art,
  fanfiction, videos and Larian-supported mods and incorporate Wizards of the Coast's Fan Content
  Policy; they don't clearly allow redistributing Larian's maps. Larian's IP FAQ lists maps among
  the content not to reuse in other apps, and the Steam EULA allows its image files for personal,
  non-commercial use.
- **bg3.wiki's map files** are Larian's game textures, "converted from the game files" by a wiki
  editor, with no licence tag on their file pages. The wiki's own text licences don't cover them
  (see its copyrights page). Its cropped Sword Coast map is a Wizards of the Coast map.
- **Fan maps** (John Stevenson's and SirInkman's Sword Coast maps, the Dexerto fan overworld) are
  copyrighted, with no reuse licence, and mostly of the older games' Sword Coast.
- **Community projects:** `parawanderer/bg3-maps` is 3D modding-toolkit levels; BG3 Atlas (MIT) is an
  in-game mod that reads its points from the game files, with no tiles.
- **MapGenie** and the sites built on it (interactive-game-maps.github.io) are ruled out: see
  [mapgenie-personal-use.md](mapgenie-personal-use.md).

So, as for GTA VI's detailed tiles, the pack declares the maps and `tools/add_bg3_maps.py` downloads
the images into the owner's own data volume for personal use (`packs/*/assets/bg3-wiki/` is
gitignored, and the Docker image has none). Until it is run the maps are blank. The four are the
wiki's `Category:Region_map_images` textures, each a top-down image drawn in the game's own scale:

| Map id | File | Size |
| --- | --- | --- |
| wilderness (Act 1) | Map_Wilderness_A_Terrain_Tex.webp | 1438 x 1222 |
| underdark | Map_Underdark_A_Terrain_Tex.webp | 896 x 896 |
| shadow-cursed-lands (Act 2) | Map_Shadow-Cursed_Lands_A_Terrain_Tex.webp | 1408 x 1536 |
| lower-city (Act 3) | Map_Lower_City_A_Terrain_Tex.webp | 1536 x 1024 |

The tool reads robots.txt first (`/w/images/` is allowed), waits 3 seconds between requests, uses a
plain User-Agent and stops at anything that isn't a WebP of the declared size, and never works round
a bot check. Act 3 has only the Lower City: the wiki has no texture for the other districts.

The textures are the game's own resolution, so zoomed in they are soft. `--sharp` (Pillow) cuts a 2x and 4x
Lanczos-scaled, lightly sharpened pyramid into `assets/bg3-sharp/` (gitignored; about 12 MB, 26 s) and writes
a default "Sharp" style to the server's `map-styles.yaml`; the packs stop at zoom 2. It cannot add detail.
Sharper maps (MapGenie's, say) are not fetched: see [mapgenie-personal-use.md](mapgenie-personal-use.md).
A server owner can list any pyramid cut to the image's pixel grid as a further local style.

The wiki's [Waypoints](https://bg3.wiki/wiki/Waypoints) page (rev 415090) gives game X/Y coordinates
for 40 waypoints (19 in Act 1, 8 in Act 2, 13 in Act 3). They are the way to place pins once a map's
scale and origin are worked out (a "Map Markers Shadow-Cursed Lands" texture has the in-game markers
baked in, which can calibrate that map). No pins are placed yet.

## Not used

- **Steam's schema.** `ISteamUserStats/GetSchemaForGame` needs an API key, so the achievements
  carry no `steam:` names yet and are ticked by hand. Run the importer with `--schema` and a
  schema fetched with your own key to add them; it matches by display name (Steam app 1086940).
  The Steam sync code, key and profile are untouched: nothing here uses a key.
