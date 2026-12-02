"""Steam achievement sync.

Steam is one *sync source*: it reports which achievements a player has
unlocked, and the pack links achievements to checklist entries
(`steam: <API name>` on an entry, plus optional `implies:` keys). A sync
marks those entries done with source "steam". It never unticks anything,
and skips entries the player unticked themselves (see ProgressStore).

Steam Web API, ISteamUserStats/GetPlayerAchievements/v1: needs an API key
(https://steamcommunity.com/dev/apikey) and the player's game details set to
public.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from .packs import Mode
from .progress import ProgressStore

log = logging.getLogger("cairn")

API = "https://api.steampowered.com/ISteamUserStats/GetPlayerAchievements/v1/"
STEAM_ID_RE = re.compile(r"^7656119\d{10}$")

# Returns {achievement API name: unlock time (unix seconds)} for unlocked ones.
Fetcher = Callable[[int, str, str], dict[str, int]]


class SteamError(Exception):
    """Steam refused or failed; the message is safe to show the player."""


def fetch_unlocked(app_id: int, steam_id: str, key: str) -> dict[str, int]:
    query = urllib.parse.urlencode({"appid": app_id, "steamid": steam_id, "key": key})
    try:
        with urllib.request.urlopen(f"{API}?{query}", timeout=20) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as exc:
        try:
            message = json.load(exc).get("playerstats", {}).get("error")
        except (ValueError, AttributeError):
            message = None
        if exc.code in (401, 403) and not message:
            message = "Steam refused the request: check the API key, and that the profile's game details are public"
        raise SteamError(message or f"Steam returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise SteamError(f"Could not reach Steam: {exc}") from None
    stats = body.get("playerstats", {})
    if not stats.get("success", False):
        raise SteamError(stats.get("error") or "Steam did not return achievements")
    return {a["apiname"]: int(a.get("unlocktime") or 0) for a in stats.get("achievements", []) if a.get("achieved")}


SUMMARIES_API = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/"


def fetch_summary(steam_id: str, key: str) -> dict[str, str]:
    """Public persona name and avatar for a SteamID64 ({} if unavailable)."""
    query = urllib.parse.urlencode({"steamids": steam_id, "key": key})
    try:
        with urllib.request.urlopen(f"{SUMMARIES_API}?{query}", timeout=20) as resp:
            players = json.load(resp).get("response", {}).get("players", [])
    except (urllib.error.URLError, TimeoutError, ValueError):
        return {}
    if not players:
        return {}
    p = players[0]
    return {"name": str(p.get("personaname") or ""), "avatar": str(p.get("avatarmedium") or "")}


@dataclass
class SyncResult:
    unlocked: int  # linked achievements the player has
    linked: int  # achievements this mode links to entries
    added: list[str]  # item keys newly marked done

    def to_api(self) -> dict:
        return {"unlocked": self.unlocked, "linked": self.linked, "added": self.added}


def app_id(mode: Mode) -> int | None:
    steam = mode.game.platforms.get("steam") if isinstance(mode.game.platforms, dict) else None
    value = steam.get("app_id") if isinstance(steam, dict) else None
    return int(value) if value else None


def can_sync(mode: Mode) -> bool:
    return app_id(mode) is not None and bool(mode.steam_items())


def sync_mode(
    progress: ProgressStore, profile: str, mode: Mode, steam_id: str, key: str, fetch: Fetcher = fetch_unlocked
) -> SyncResult:
    if not can_sync(mode):
        raise SteamError("this mode has no Steam achievements to sync")
    unlocked = fetch(app_id(mode), steam_id, key)
    linked = mode.steam_items()
    keys: set[str] = set()
    when: dict[str, str] = {}  # item -> unlock time, the earliest where several achievements imply it
    hits = 0
    for name, item in linked.items():
        if name in unlocked:
            hits += 1
            keys.add(item.key)
            keys.update(item.implies)
            if unlocked[name] > 0:
                at = datetime.fromtimestamp(unlocked[name], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                for k in (item.key, *item.implies):
                    when[k] = min(when.get(k, at), at)
    added = progress.apply_sync(profile, mode, keys, "steam", when)
    if added:
        # Done items mean the player has reached their spoiler level.
        items = mode.checklist_items()
        for k in added:
            if k in items:
                progress.reveal_at_least(profile, mode, items[k].spoiler)
    progress.set_setting(profile, mode, "steam_last_sync", json.dumps({
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "unlocked": hits, "added": len(added),
        "ticked": added[:1000],  # so the panel can list them after a reload
    }))
    return SyncResult(unlocked=hits, linked=len(linked), added=added)
