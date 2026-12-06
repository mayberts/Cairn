# 5. Saves are fetched from the player's OneDrive through Microsoft Graph

Date: 2026-12-06. Status: accepted.

## Context

Save import needs the player to upload the file after each session. The owner's Red Dead Redemption 2 saves already sync to their OneDrive (Microsoft 365 Business). They wanted Cairn to fetch the save by itself, and to name the exact file to use (e.g. `SRDR30015`), as the game writes several saves into one folder.

We considered other routes. A watcher on the gaming PC that uploads to Cairn needs software installed and running there. rclone or a synced folder on the server gives the server access to the whole drive, outside Cairn's control. An "anyone with the link" OneDrive share would expose the save folder to anyone who learns the link. Graph, with a delegated read-only permission, keeps the access per player, revocable and inside Cairn.

## Decision

- **Server configuration:** the owner registers one Entra app (public client) and sets `CAIRN_ONEDRIVE_CLIENT_ID`, plus `CAIRN_ONEDRIVE_TENANT` for a single-tenant app. There's no client secret. Unset, the feature is off and its routes say so.
- **Sign-in:** the OAuth 2.0 device code flow. Cairn shows a code, the player enters it at Microsoft's page on any device, and the browser polls Cairn, which asks Microsoft's token endpoint (no faster than the interval Microsoft gives). Using no redirect URI means nothing about Cairn's address has to be registered, and it works behind any proxy.
- **Scopes:** `Files.Read offline_access`, the smallest set that reads the player's own files and lasts past an hour. The account's display name comes from the drive's owner, so `User.Read` isn't needed.
- **Secrets:** only the refresh token is stored. It's Fernet-encrypted (from `cryptography`, already a dependency for save decryption), under a key from `CAIRN_SECRET_KEY` or a `cairn-secret.key` file created with mode 0600 next to the database. A copy of the database alone therefore holds no usable token. Tokens and links sit in their own tables (`onedrive_accounts`, `onedrive_links`), so profile backups never include them. Access tokens stay in memory. A rotated refresh token replaces the old one.
- **What's fetched:** per profile and mode, a folder path relative to the drive root, and a file name. A name with `*`, `?` or `[` is a pattern, and the newest match (by `lastModifiedDateTime`) is used. Game knowledge such as `SRDR3*` stays in what the player types, not in code.
- **When:** a background thread checks every link every `CAIRN_ONEDRIVE_MINUTES` (default 10). It compares the file's eTag with the one last imported, and downloads only on a change. The download uses Graph's short-lived pre-authenticated download URL, with no bearer token sent to it. Graph doesn't promise that URL on every response (children listings leave it out), so the fallback is `/content` with the token as an unredirected header: it doesn't follow Graph's redirect to the storage host. **Check now** always downloads. With sign-in on, only players with a current session are checked, as for Steam (ADR 0004).
- **Import:** the downloaded bytes go through `saves.import_save`, the upload's own path, so OneDrive ticks are source `save`, only add, and never re-tick what the player unticked (ADR 0003). The save's local timestamp uses the time zone the browser reported when the link was saved.
- **Failures** are recorded on the link (or the account, when Microsoft ends the sign-in) and shown in the panel. They never stop other players' checks.
- **HTTP** uses the standard library, as `steam.py` does. The transport is one small class, so tests use a fake Microsoft.

## Consequences

- Players can revoke Cairn at any time from their Microsoft account, as well as with **Disconnect**.
- An organisation's tenant may require admin consent for third-party apps. The owner, who is the admin of their own tenant, can grant it in the app registration.
- Anyone with both the data volume and the key (by default, in the same volume) can read the players' files until the tokens are revoked. Setting `CAIRN_SECRET_KEY` outside the volume narrows that.
- The same link model fits other cloud drives later; only `onedrive.py` knows about Microsoft.
