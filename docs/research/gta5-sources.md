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

## Not used yet

- **GTA Wiki** (gta.fandom.com) has 100% completion requirements, Strangers and Freaks, stunt
  jumps, spaceship parts and so on. Fandom wikis' text is CC BY-SA
  (https://www.fandom.com/licensing), which allows adapting it with attribution, as the Red Dead
  packs do. Check the page's own footer before importing, and read it through the MediaWiki API
  (`api.php?action=parse&prop=wikitext|revid`), as the HTML pages refuse automated fetches.
- **Maps.** Rockstar serves no web map tiles for GTA V, and fan map sites' data and tiles aren't
  licensed for reuse, so the pack has no map.
- **Saves.** The PC save format isn't researched; nothing is read from saves.
