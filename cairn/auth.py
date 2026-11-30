"""Sign in through Steam (OpenID 2.0) and server-side sessions.

Steam's OpenID provider tells Cairn which Steam account signed in. No API key
is involved and Cairn never sees a password. The flow:

1. /auth/steam/login redirects to Steam with return_to = <public URL>/auth/steam/callback.
2. Steam redirects back with a signed assertion (openid.* query parameters).
3. Cairn checks the assertion's fields, then asks Steam directly whether it is
   valid (openid.mode=check_authentication). Only then is the SteamID64 trusted.

Sessions live in SQLite: the cookie holds a random id, so signing out (or
deleting the row) ends a session immediately.
"""

from __future__ import annotations

import calendar
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

STEAM_OPENID = "https://steamcommunity.com/openid/login"
OPENID_NS = "http://specs.openid.net/auth/2.0"
IDENTIFIER_SELECT = "http://specs.openid.net/auth/2.0/identifier_select"
CLAIMED_ID_RE = re.compile(r"^https://steamcommunity\.com/openid/id/(7656119\d{10})$")
SESSION_COOKIE = "cairn_session"
SESSION_DAYS = 30
NONCE_MAX_AGE = 15 * 60  # seconds

# Posts the assertion back to Steam; returns the response body.
Verifier = Callable[[dict[str, str]], str]


class AuthError(Exception):
    """Sign-in failed; the message is safe to show."""


def callback_url(public_url: str) -> str:
    return public_url.rstrip("/") + "/auth/steam/callback"


def login_url(public_url: str) -> str:
    params = {
        "openid.ns": OPENID_NS,
        "openid.mode": "checkid_setup",
        "openid.return_to": callback_url(public_url),
        "openid.realm": public_url.rstrip("/") + "/",
        "openid.identity": IDENTIFIER_SELECT,
        "openid.claimed_id": IDENTIFIER_SELECT,
    }
    return f"{STEAM_OPENID}?{urllib.parse.urlencode(params)}"


def ask_steam(params: dict[str, str]) -> str:
    data = urllib.parse.urlencode({**params, "openid.mode": "check_authentication"}).encode()
    req = urllib.request.Request(STEAM_OPENID, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AuthError(f"Could not reach Steam to confirm the sign-in: {exc}") from None


def _nonce_time(nonce: str) -> float | None:
    # OpenID nonces start with a UTC timestamp, e.g. 2026-11-30T14:20:01Z...
    try:
        return float(calendar.timegm(time.strptime(nonce[:20], "%Y-%m-%dT%H:%M:%SZ")))
    except ValueError:
        return None


class AuthStore:
    def __init__(self, db_path: Path | str):
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, steam_id TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS openid_nonces (nonce TEXT PRIMARY KEY, seen REAL NOT NULL);
            """)

    def verify(self, params: dict[str, str], public_url: str, ask: Verifier = ask_steam) -> str:
        """Check a Steam OpenID callback. Returns the SteamID64 or raises AuthError."""
        if params.get("openid.mode") == "cancel":
            raise AuthError("Sign-in was cancelled.")
        if params.get("openid.mode") != "id_res" or params.get("openid.ns") != OPENID_NS:
            raise AuthError("That was not a Steam sign-in response.")
        if params.get("openid.op_endpoint") != STEAM_OPENID:
            raise AuthError("The sign-in did not come from Steam.")
        if params.get("openid.return_to") != callback_url(public_url):
            raise AuthError("The sign-in was meant for a different address. Check CAIRN_PUBLIC_URL.")
        match = CLAIMED_ID_RE.match(params.get("openid.claimed_id", ""))
        if not match or params.get("openid.identity") != params.get("openid.claimed_id"):
            raise AuthError("Steam did not return a valid account.")
        signed = set(params.get("openid.signed", "").split(","))
        if not {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce", "assoc_handle"} <= signed:
            raise AuthError("The sign-in response is missing signed fields.")
        nonce = params.get("openid.response_nonce", "")
        issued = _nonce_time(nonce)
        if issued is None or abs(time.time() - issued) > NONCE_MAX_AGE:
            raise AuthError("The sign-in response has expired. Please try again.")
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM openid_nonces WHERE seen < ?", (time.time() - 2 * NONCE_MAX_AGE,))
            if self._conn.execute("SELECT 1 FROM openid_nonces WHERE nonce = ?", (nonce,)).fetchone():
                raise AuthError("That sign-in response was already used.")
            self._conn.execute("INSERT INTO openid_nonces VALUES (?, ?)", (nonce, time.time()))
        reply = ask({k: v for k, v in params.items() if k.startswith("openid.")})
        if not re.search(r"^is_valid\s*:\s*true\s*$", reply, re.MULTILINE):
            raise AuthError("Steam did not confirm the sign-in.")
        return match.group(1)

    def create_session(self, steam_id: str) -> str:
        sid = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            self._conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (sid, steam_id, now, now + SESSION_DAYS * 86400))
        return sid

    def session_steam_id(self, sid: str | None) -> str | None:
        if not sid:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT steam_id FROM sessions WHERE id = ? AND expires > ?", (sid, time.time())
            ).fetchone()
        return row[0] if row else None

    def end_session(self, sid: str | None) -> None:
        if sid:
            with self._lock, self._conn:
                self._conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))


def profile_for(steam_id: str) -> str:
    """Progress profile name for a signed-in Steam account."""
    return f"steam-{steam_id}"
