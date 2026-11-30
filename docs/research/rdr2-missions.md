# RDR2 story missions: source and licence

Checked 2026-11-30.

## Source

The Red Dead Wiki (Fandom) page [Missions in Redemption 2](https://reddead.fandom.com/wiki/Missions_in_Redemption_2), revision 475505 (2026-09-07). It was read through the wiki's MediaWiki API (`api.php?action=parse&prop=wikitext`). The HTML page sits behind a Cloudflare bot check, which was not bypassed.

## Licence

The wiki's `siteinfo` API reports its rights as **CC-BY-SA** (https://www.fandom.com/licensing). `packs/rdr2/story/checklists/story.yaml` is adapted from the page, so:

- it credits the page in its header and in `packs/rdr2/game.yaml` `sources`;
- it is shared under the same licence. This applies to that data file only, not to Cairn's code.

## How the page was turned into a checklist (`tools/import_rdr2_missions.py`)

The page gives each chapter as a flowchart of branches, so a mission can appear on several branches. Each mission is listed once, in the chapter and position where the page first names it. Corrections taken from the page's own notes:

- "That's Murfree Country", "A Fork in the Road" and "Icarus and Friends" are listed under Chapter 5 as ways into Chapter 6. The page's trivia counts them as Chapter 6 missions, so they go in Chapter 6.
- "Money Lending and Other Sins IV" appears only in the trivia, as an optional Chapter 3 mission. It is added to Chapter 3.
- "Ending Credits" (Epilogue 2) is described as an optional credits sequence. It is left out.
- Missions the page marks optional, as a cutscene, or as an honor mission get a note.

All 119 wiki link targets were checked to exist through the API.

## Counts against the page

| Section | Cairn | Page says |
|---------|-------|-----------|
| Chapter 1 | 6 | 6 |
| Chapter 2 | 24 | 24, counting "Money Lending and Other Sins II" as three and excluding "An American Pastoral Scene" (playable in Chapter 2 or 3) |
| Chapter 3 | 19 | 20, counting "Money Lending and Other Sins IV" as two |
| Chapter 4 | 17 | 16, plus the "Lost and Not Quite Found" cutscene |
| Chapter 5 | 7 | 7 |
| Chapter 6 | 27 | 25, splitting "Money Lending and Other Sins VI" in two and excluding "Of Men and Angels" (dialogue only) |
| Epilogue 1 | 11 | 11 |
| Epilogue 2 | 12 | 12 |

Every row except Chapter 2 reconciles once the page's counting rules are applied. On those rules, Chapter 2 would be 25 (Cairn's 24, minus "An American Pastoral Scene", plus two for "Money Lending and Other Sins II"), one more than the page's 24. The page does not say which mission it leaves out. The page's introduction also gives "109 missions (94 story, 15 honor)", which does not match its own per-chapter lists. **Check Chapter 2 in-game.**
