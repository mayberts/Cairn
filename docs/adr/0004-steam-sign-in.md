# 4. Friends sign in through Steam; one server key syncs everyone

Date: 2026-11-30. Status: accepted.

## Context

The owner wants friends to use Cairn and its Steam sync without each getting a Steam Web API key. Cairn will be reachable at a public HTTPS address. Until now there were no accounts: progress belonged to a `?profile=` query value, and anyone who could reach the app could edit.

## Decision

- **Sign-in:** Steam OpenID 2.0 ("Sign in through Steam"). No API key is involved.
  - `/auth/steam/login` sets a short-lived random state cookie and sends `return_to = <CAIRN_PUBLIC_URL>/auth/steam/callback?state=<state>`. A sign-in can therefore only finish in the browser that started it, which prevents login CSRF.
  - The callback checks the assertion's fields: mode, namespace, OP endpoint, that `return_to` matches this browser's state, a well-formed claimed id (full match), the required signed fields, and a nonce under 15 minutes old.
  - It then confirms the assertion with Steam (`check_authentication`) before trusting the SteamID64. Only after that is the nonce recorded, so it can't be used again.
- **Who may sign in:** SteamIDs in `CAIRN_ADMINS` or `CAIRN_USERS`, or anyone with `CAIRN_USERS=*`. The owner wanted open sign-in without approving people, so `.env.example` uses `*`. The code's own default stays admins only, so a missing setting can't open the server. The list is checked on every request, so removing someone ends their access.
- **Quota:** background sync only covers players with a current session (signed in within 30 days), so open sign-in can't build up a growing set of synced accounts.
- **Sessions:** server-side in SQLite, stored as a SHA-256 of the random id. The cookie is `__Host-cairn_session` over HTTPS (so sibling subdomains can't set it): HttpOnly, SameSite=Lax and Secure, lasting 30 days. Sign-out deletes the session row.
- **Profiles:** each account's profile is `steam-<SteamID64>`, and its Steam ID is set from the sign-in, not typed in. `?profile=` is ignored when signed in.
- **Achievements:** the server's single `STEAM_API_KEY` reads every signed-in player's achievements, which needs their game details to be public.
- **Editing:** marker editing needs both `CAIRN_EDITING=1` and a SteamID in `CAIRN_ADMINS`.
- **CSRF:** changing requests are refused if their `Origin` is not the public URL's origin (compared in normalised form), or if they carry `Sec-Fetch-Site: cross-site` or `same-site`. This is on top of SameSite cookies.
- **Failing closed:** the guard matches the routed path (without any `root_path`), and in sign-in mode any request without an authenticated user gets 401. It never falls back to `?profile=`.
- **Unauthenticated endpoints:** `/api/health` and `/api/config` stay open, for the container health check and the sign-in screen.
- **Existing progress:** the first SteamID in `CAIRN_ADMINS`, on its first sign-in, takes over the pre-sign-in `default` profile. This is checked and moved in one transaction, and only if the admin's profile is empty.
- **Errors:** sign-in errors reach the browser only as fixed codes, which the UI maps to fixed messages, so no arbitrary text can be injected onto the sign-in screen.
- **Default:** `CAIRN_AUTH` defaults to `none`, so LAN setups keep working. `steam` refuses to start without `CAIRN_PUBLIC_URL`.

## Consequences

- No new dependencies: OpenID verification and sessions use the standard library.
- Friends' progress and Steam IDs are stored on the owner's server. Only the public persona name and avatar are fetched.
- The owner's API key quota (100,000 calls a day) is shared. Background sync makes one call per player per syncable mode every `CAIRN_SYNC_HOURS`.
