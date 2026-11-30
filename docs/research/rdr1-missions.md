# Red Dead Redemption (1): missions, source and licence

Checked 2026-11-30.

## Source

The Red Dead Wiki page [Missions in Redemption](https://reddead.fandom.com/wiki/Missions_in_Redemption), revision 475341, read through the wiki's MediaWiki API, as for RDR2 (see [rdr2-missions.md](rdr2-missions.md)). The wiki's text is CC BY-SA. The generated checklists credit it in their headers and in `packs/rdr1/game.yaml`, and are shared under the same licence.

## What the page gives, and what Cairn takes

| Page section | Entries | In Cairn |
|--------------|---------|----------|
| Single Player: New Austin, Nuevo Paraíso, West Elizabeth | 57, by region and mission giver | `rdr1/story` checklist `story.yaml`, in 5 spoiler parts |
| Strangers | 19 | `rdr1/story` checklist `strangers.yaml`. "I Know You" is noted as not needed for 100%, which the page says. |
| Outlaws to the End | 6 | **Left out.** These are co-op multiplayer missions, not single-player progress. |
| Undead Nightmare | 8 main, 6 side | `rdr1/undead-nightmare` checklist `missions.yaml` |

All 90 wiki link targets were checked to exist through the API.

## Story parts (spoiler levels)

The page groups missions by region and giver, not by chapter. The parts follow the mission pages' infobox `previous` and `next` links:

1. **New Austin** (25)
2. **Nuevo Paraíso** (16)
3. **West Elizabeth:** Edgar Ross and Harold MacDougal (7)
4. **Beecher's Hope:** Abigail Marston, Jack Marston and Uncle (8). "The Outlaw's Return" has `previous` = the Edgar Ross missions.
5. **The last mission:** "The Last Enemy That Shall Be Destroyed" (1). Its `previous` is Jack Marston's missions, and its `next` is only Strangers.

The level names are just "Part 1" to "Part 5", so a hidden part reveals nothing. Within a part, missions keep the page's giver grouping rather than an exact play order, which the page does not give.

## Steam achievements

App 2668510 has 51 achievements (`ACH01`–`ACH51`), from `GetSchemaForGame` (fetched by the owner with their own key). The descriptions don't mark Undead Nightmare achievements, except ACH47 and ACH48, so the mode split follows the grouping rows of the Red Dead Wiki page [Trophies/Achievements in Redemption](https://reddead.fandom.com/wiki/Trophies/Achievements_in_Redemption) (revision 469767). Every achievement matched a row:

| Wiki group | Steam achievements | Cairn mode |
|------------|--------------------|------------|
| Red Dead Redemption | ACH01–ACH39 | story |
| Legends and Killers DLC | ACH40 (Axe Master) | story |
| Liars and Cheats DLC | ACH41 (Master Exploder) | story |
| Undead Nightmare DLC | ACH42–ACH51 | undead-nightmare |

These give 41 story achievements (12 hidden) and 10 for Undead Nightmare (8 hidden). Hidden ones are `secret` entries, so their names stay hidden until unlocked. The wiki notes that the PC version has no multiplayer achievements, which fits Steam's 51.

## Not covered yet

- **Maps and markers:** see [rdr1-map-sources.md](rdr1-map-sources.md).
- **Other checklists:** ambient challenges, outfits, gang hideouts and treasure hunts. These are candidates once a source is chosen.
