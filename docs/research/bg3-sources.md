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

## Not used

- **Maps.** The game's maps are Larian's art, and the wiki's are that art. No map is shipped; a
  map image you're allowed to use can go in `assets/` of your data volume.
- **Steam's schema.** `ISteamUserStats/GetSchemaForGame` needs an API key, so the achievements
  carry no `steam:` names yet and are ticked by hand. Run the importer with `--schema` and a
  schema fetched with your own key to add them; it matches by display name (Steam app 1086940).
  The Steam sync code, key and profile are untouched: nothing here uses a key.
