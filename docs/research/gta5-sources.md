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
- **Links.** The letter scraps, spaceship parts and stunt jumps entries count the collectible
  checklists below (all 50, all 50, any 25), so they fill in as you go. The two flight entries use
  `needs` on "Close Shave" (all Under the Bridge and Knife Flights), which guarantees them. An
  entry's `needs` has one source, so the collectible entries don't also follow "From Beyond the
  Stars" or "Show Off": those come only after all 50, long after the 100% entry is met.
  "Career Criminal" (100%) isn't linked: an entry can't count the checklist it's in.
- **Endings.** The page names the three ending choices; the checklist says only that any ending
  counts, to avoid spoilers.

## GTA Wiki: collectibles (used)

- **Pages.** "Letter Scraps/locations" (revision 2041249), "Spaceship Parts/locations" (revision
  1999703) and "Unique Stunt Jumps in GTA V" (revision 2071503; "Stunt Jumps in GTA V" redirects
  there), read through the API. Each has one table of 50 numbered rows; for stunt jumps the row
  gives the ramp, the area and where to land.
- **Checklists.** `tools/import_gta5_collectibles.py` writes `letter-scraps.yaml`,
  `spaceship-parts.yaml` and `stunt-jumps.yaml` in the Story mode, keeping the wiki's numbering
  (the GTA Series Videos order for stunt jumps). Images and the wiki's own map images aren't copied.
- **More pages.** "Epsilon Tract" (revision 2075959; ten unnumbered rows, Marnie's clue then the
  place, collected in that order), "Nuclear Waste/locations" (revision 2000105, 30 rows),
  "Submarine Pieces/locations" (revision 2000104, 30 rows) and "Peyote Plants in GTA V" (revision
  2076470). The peyote page has three tables: the playable animals (not used), the 27 plants
  ("N. Land", "N. Sea", "N. Air") and the 7 golden plants by weekday. The plants and the golden
  plants are two sections of one checklist. The page says the 21 land-based plants (land and air)
  give the hidden "Cryptozoologist" achievement. Nothing links the collectibles to their
  achievements ("Cryptozoologist", "Waste Management"): those achievements come from Steam, and
  the achievement file is generated, so hand-added links would be lost on re-import.
- **Ticked by hand.** No map pins (no usable map) and no save reading.

## GTA Wiki: Strangers and Freaks (used)

- **Page.** "Strangers and Freaks" (revision 2081782): one table per character, with the mission
  cell coloured by protagonist (#6db7d1 Michael, #fea252 Trevor, #abebaa Franklin), and
  rowspans for shared cells. Maude Eccles' table lists the four bail bond targets instead of
  missions; each target is an entry. The rampages table has no description column. "Cut Missions"
  is left out.
- **Checklist.** `tools/import_gta5_strangers.py` writes `strangers-and-freaks.yaml`: Michael 12,
  Trevor 29 (matching the 100% page's "12 of Michael's" and "29 of Trevor's, including all 5
  rampages"). Franklin's 24 stay on the 100% checklist. Each entry has what to do, when it unlocks
  and where it starts.
- **Spoilers.** An unlock naming one of the three final missions (which name the endings) is
  written as "after the last story mission, in some endings".

## Not used yet

- **More GTA Wiki pages**: hidden packages,
  monkey mosaics, the Murder Mystery. Same licence; read through the API, as the HTML pages refuse
  automated fetches.
- **Maps.** Rockstar serves no web map tiles for GTA V, and fan map sites' data and tiles aren't
  licensed for reuse, so the pack has no map.
- **Saves.** The PC save format isn't researched; nothing is read from saves.
