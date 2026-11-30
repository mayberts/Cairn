# 4. Friends sign in through Steam; one server key syncs everyone

Date: 2026-11-30. Status: accepted.

## Context

The owner wants friends to use Cairn and its Steam sync without each getting a Steam Web API key. Cairn will be reachable at a public HTTPS address. Until now there were no accounts: progress belonged to a `?profile=` query value, and anyone who could reach the app could edit.

## Decision

- **Sign-in:** Steam OpenID 2.0 ("Sign in through Steam"). Cairn verifies each assertion's fields: mode, namespace, OP endpoint, `return_to` equal to `<CAIRN_PUBLIC_URL>/auth/steam/callback`, a well-formed claimed id, the required signed fields, and a fresh nonce used once. It then confirms the assertion with Steam (`check_authentication`) before trusting the SteamID64. No API key is involved.
- **Sessions:** server-side in SQLite. The cookie holds a random id and is HttpOnly, SameSite=Lax and Secure over HTTPS, and lasts 30 days. Sign-out deletes the session row.
- **Profiles:** each account's profile is `steam-<SteamID64>`, and its Steam ID is set from the sign-in, not typed in. `?profile=` is ignored when signed in.
- **Achievements:** the server's single `STEAM_API_KEY` reads every signed-in player's achievements, which needs their game details to be public.
- **Editing:** marker editing needs both `CAIRN_EDITING=1` and a SteamID in `CAIRN_ADMINS`.
- **CSRF:** changing requests whose `Origin` is not the public URL's origin are refused, on top of SameSite cookies.
- **Unauthenticated endpoints:** `/api/health` and `/api/config` stay open, for the container health check and the sign-in screen.
- **Existing progress:** the first admin sign-in takes over the pre-sign-in `default` profile, if the admin's profile is empty.
- **Default:** `CAIRN_AUTH` defaults to `none`, so LAN setups keep working. `steam` refuses to start without `CAIRN_PUBLIC_URL`.

## Consequences

- No new dependencies: OpenID verification and sessions use the standard library.
- Friends' progress and Steam IDs are stored on the owner's server. Only the public persona name and avatar are fetched.
- The owner's API key quota (100,000 calls a day) is shared. Background sync makes one call per player per syncable mode every `CAIRN_SYNC_HOURS`.
