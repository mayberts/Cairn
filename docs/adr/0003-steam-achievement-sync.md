# 3. Steam sync marks checklist entries done, and never undoes the player

Date: 2026-11-30. Status: accepted.

## Context

Cairn should tick progress automatically where a platform can tell it. Steam exposes a player's unlocked achievements (ISteamUserStats/GetPlayerAchievements, which needs an API key and the player's game details set to public). RDR2 also defines 100 stats (`AchievementStat_1` to `_100`), but they are unnamed and returned nothing for a player with no progress. Whether they count collectibles is unknown, so they are not used yet.

## Decision

- Achievements are ordinary checklist entries linked with `steam: <API name>`, generated from Steam's achievement list. Hidden achievements are `secret` entries.
- An entry can `imply` other items, marker or checklist, that are certainly done once it is. This is only for guarantees, not guesses.
- A sync only adds done marks, tagged with source `steam`. A player's untick is recorded and wins over later syncs until the player ticks the item again.
- The API key is server configuration (`STEAM_API_KEY`). The player's SteamID64 is a profile setting. Syncs run on demand ("Sync now") and in the background every `CAIRN_SYNC_HOURS`.
- Requests use Python's standard library, so no new dependency.

## Consequences

- Achievements give category-level or milestone signals, not individual collectibles. Per-item collectible sync would need another source, such as the unnamed stats once they can be mapped, or a save file.
- RDR2 ships without `implies` links for now. The candidates either depend on interpreting achievement wording or are hidden achievements whose chapter is not confirmed. Links can be added to the pack without code changes.
- The same model fits other sources later, such as Stardew save files: anything that reports "done" for keys.
