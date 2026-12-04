# RDR2 challenges and 100% completion: sources and licence

Checked 2026-12-04.

## Sources

Both pages are on the Red Dead Wiki (Fandom) and were read through its MediaWiki API (`api.php?action=parse&prop=wikitext`). The HTML pages refuse automated fetches; that wasn't bypassed.

- [Single-player Challenges in Redemption 2](https://reddead.fandom.com/wiki/Single-player_Challenges_in_Redemption_2), revision 476118: nine sets (Bandit, Explorer, Gambler, Herbalist, Horseman, Master Hunter, Sharpshooter, Survivalist, Weapons Expert) of ten ranks, each with a task and a reward.
- [100% Completion (RDR2)](https://reddead.fandom.com/wiki/100%25_Completion_(RDR2)), revision 474433: the requirements the game counts under Progress > Total Completion.

## Licence

The wiki's text is **CC BY-SA** (https://www.fandom.com/licensing). `packs/rdr2/story/checklists/challenges.yaml` and `completion.yaml` are adapted from these pages, so each credits its page in its header and in `packs/rdr2/game.yaml` `sources`, and is shared under the same licence. That applies to those data files only, not to Cairn's code.

## How they became checklists

- `tools/import_rdr2_challenges.py` writes `challenges.yaml`: one entry per rank, named "N. <task>", with the reward as a note. The importer stops if a set doesn't have exactly ten ranks or the page doesn't have nine sets. Challenges are ticked by hand, because the save's challenge progress is in its stats table, which isn't mapped yet (see rdr2-save-format.md).
- `completion.yaml` is written by hand from the 100% page, in the page's order and groups. Where Cairn already tracks what a requirement counts, the entry uses `needs` (docs/pack-format.md):

| Requirement | Counts |
|---|---|
| Finish the story | the last story mission |
| A Test of Faith, A Fisher of Fish, Duchesses and Other Animals, Geology for Beginners, A Better World, A New Friend | every part of that Stranger strand |
| A treasure hunt chain | the last step of any of the eight hunts |
| All 20 dreamcatchers, all 9 graves | the map category |
| Any 5 legendary animals | 5 of the legendary animals category |
| Compendium: 50 animals, 10 equipment, 10 fish, 6 gangs, 10 horses, 20 plants, 48 weapons | that many of the compendium checklist |
| All 90 challenges | the challenges checklist |

The rest (10 Stranger strands, 5 bounties, 25 random encounters, a gang ambush, 6 hideouts, a point of interest, a cigarette card set, attribute and horse bond levels, 5 shacks, table games, 5 special characters, a bath, a show, a theatre show, crafting from six categories, and the four kinds of robbery) aren't tracked item by item, so they're ticked by hand. The graves entry is hidden until Epilogue part 2, like the page's note that the graves are only available after the story.
