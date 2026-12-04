# RDR1 challenges: sources and licence

Checked 2026-12-04.

## Sources

Red Dead Wiki (Fandom) pages, read through its MediaWiki API (`api.php?action=parse&prop=wikitext`):

- [Single-player Challenges in Redemption](https://reddead.fandom.com/wiki/Single-player_Challenges_in_Redemption), revision 475311: four sets of ten ranks (Sharpshooter, Survivalist, Master Hunter, Treasure Hunter), plus DLC weapon-mastery sets (left out).
- [Undead Nightmare Challenges](https://reddead.fandom.com/wiki/Undead_Nightmare_Challenges), revision 475941: four sets of five ranks (Undead Hunter, Undead Treasure Hunter, Undead Sharpshooter, Four Horses of the Apocalypse), plus the Explosive Rifle and Tomahawk mastery sets (left out). It gives Four Horses ranks 1–4 as one line: any of the four horses counts for each rank.
- [Undead Treasure Hunter](https://reddead.fandom.com/wiki/Undead_Treasure_Hunter), revision 454232: where each of its five treasures is (the challenges page doesn't list them).

## Licence

CC BY-SA (https://www.fandom.com/licensing). `packs/rdr1/story/checklists/challenges.yaml` and `packs/rdr1/undead-nightmare/checklists/challenges.yaml` are adapted from these pages, credit them in their headers and in `packs/rdr1/game.yaml` `sources`, and are shared under the same licence. That applies to those data files only.

## How they tick

`tools/import_rdr1_challenges.py` writes both files.

- **Treasure Hunter** ranks 1–9 are the nine treasures, found in order, so rank n links `treasure:n`: the save's count of treasures found (rdr1-save-format.md). Rank 10 is reached with the ninth treasure, so it uses `needs` on rank 9.
- **Undead Treasure Hunter** ranks 1–5 link `undead-treasure:n` the same way.
- The rest are ticked by hand. The save's `gAmbientMissions` block has one record per challenge set (`AM_SS`, `AM_MH`, `AM_SU`, `AM_TH`; `AMZSS`, `AMZMH`, `AMZFH`, `AMZTH`), and the Undead Treasure Hunter record's u32 at +8 is its rank. The other records probably hold their rank at the same place, but that isn't checked against a save yet, so nothing is linked to it.
- With the personal-use RDRMap map, a treasure pin has the same fact as its Treasure Hunter rank. One checklist entry and one pin may share a fact, so a save import ticks both.
