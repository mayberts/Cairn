# Grand Theft Auto V: sources

What the `gta5` pack is built from, and what could be added later.

## Steam achievements (used)

- **Edition.** Grand Theft Auto V Enhanced is Steam app **3240220** (released March 2025). The
  older edition, now "Legacy", is app 271590 and has its own achievement list. The pack targets
  Enhanced; a Legacy player would need a separate pack (or a second `steam.app_id`, which the
  format doesn't support).
- **List.** `GetSchemaForGame` (needs a Steam Web API key) returns 77 achievements, version 16.
  Its `gameName` is "Charm", an internal codename, so the importer's `--game-name` sets the
  file header. The keyless `GetGlobalAchievementPercentagesForApp` returns the same 77 API names.
- **Split into modes.** 26 descriptions start "GTA Online:". Eight more are Online but hidden, so
  have no description: ACHH1–ACHH4 (Be Prepared, In the Name of Science, Dead Presidents,
  Parole Day: the Heists update finales) and ACHGO2–ACHGO5 (the Doomsday Heist acts and finale).
  The Story mode gets the other 43: the story missions (hidden ACH00–ACH09), 100% completion,
  the hobbies and side activities, and the Rockstar Editor / Director Mode ones (ACHH11, ACHR*),
  which are recorded from either mode but are single-player features. "A New Perspective"
  (first person for 15 hours) counts time in either mode; it sits in Story.
- **Licence.** Names and descriptions belong to Rockstar Games; they are used, as for the other
  games, to name the entries that Steam sync ticks.

## GTA Wiki: 100% completion (used)

- **Page.** "100% Completion in GTA V", revision 2083320, read through the MediaWiki API
  (`https://gta.fandom.com/api.php?action=parse&page=100%25_Completion_in_GTA_V&prop=wikitext|revid&format=json`).
  The wiki's siteinfo gives its licence as CC BY-SA (https://www.fandom.com/licensing), so the
  checklist is adapted with attribution and shared under the same licence, as the Red Dead packs are.
- **Checklist.** `packs/gta5/story/checklists/completion.yaml`, written by hand from the page: 58
  entries. The page's own counts are kept where it gives them ("any 14 random events", "25 of the
  50 stunt jumps"). The six shooting-range weapon groups are one entry each (three challenges).
  Franklin's 24 Strangers and Freaks missions are listed singly, including the four that add no
  percentage but unlock the next one, since they must be done.
- **Achievement links.** Three entries use `needs` on an achievement that guarantees them: "From
  Beyond the Stars" (all spaceship parts), "Show Off" (all stunt jumps, so 25 of them) and "Close
  Shave" (all Under the Bridge and Knife Flights). "Career Criminal" (100%) isn't linked: an
  entry can't count the checklist it's in.
- **Endings.** The page names the three ending choices; the checklist says only that any ending
  counts, to avoid spoilers.

## Not used yet

- **More GTA Wiki pages**: collectible lists (letter scraps, spaceship parts, stunt jumps) and the
  other Strangers and Freaks. Same licence; read through the API, as the HTML pages refuse
  automated fetches.
- **Maps.** Rockstar serves no web map tiles for GTA V, and fan map sites' data and tiles aren't
  licensed for reuse, so the pack has no map.
- **Saves.** The PC save format isn't researched; nothing is read from saves.
