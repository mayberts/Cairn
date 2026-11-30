"""Sign in through Steam (OpenID 2.0) and server-side sessions.

Steam's OpenID provider tells Cairn which Steam account signed in. No API key
is involved and Cairn never sees a password. The flow:

1. /auth/steam/login sets a short-lived random state cookie and redirects to
   Steam with return_to = <public URL>/auth/steam/callback?state=<state>.
2. Steam redirects back with a signed assertion (openid.* query parameters).
3. Cairn checks the assertion's fields, including that return_to carries the
   state from *this* browser's cookie (so a sign-in can't be completed in
   someone else's browser), then asks Steam directly whether it is valid
   (openid.mode=check_authentication). Only then is the SteamID64 trusted,
   and its nonce is recorded so it can't be used again.

Sessions live in SQLite under a hash of their id: the cookie holds a random
id, so signing out (or deleting the row) ends a session immediately.
"""

from __future__ import annotations

import calendar
import hashlib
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
CLAIMED_ID_RE = re.compile(r"https://steamcommunity\.com/openid/id/(7656119\d{10})")
SESSION_DAYS = 30
STATE_MINUTES = 15
NONCE_MAX_AGE = STATE_MINUTES * 60  # seconds
REQUIRED_SIGNED = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce", "assoc_handle"}

# Posts the assertion back to Steam; returns the response body.
Verifier = Callable[[dict[str, str]], str]


class AuthError(Exception):
    """Sign-in failed. `code` is a fixed identifier the UI maps to a message."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(detail or code)


def callback_url(public_url: str) -> str:
    return public_url.rstrip("/") + "/auth/steam/callback"


def return_to(public_url: str, state: str) -> str:
    return f"{callback_url(public_url)}?{urllib.parse.urlencode({'state': state})}"


def new_state() -> str:
    return secrets.token_urlsafe(24)


def login_url(public_url: str, state: str) -> str:
    params = {
        "openid.ns": OPENID_NS,
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to(public_url, state),
        "openid.realm": public_url.rstrip("/") + "/",
        "openid.identity": IDENTIFIER_SELECT,
        "openid.claimed_id": IDENTIFIER_SELECT,
    }
    return f"{STEAM_OPENID}?{urllib.parse.urlencode(params)}"


def ask_steam(params: dict[str, str]) -> str:
    data = urllib.parse.urlencode({**params, "openid.mode": "check_authentication"}).encode()
    req = urllib.request.Request(STEAM_OPENID, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AuthError("unreachable", f"could not reach Steam: {exc}") from None


def _nonce_time(nonce: str) -> float | None:
    # OpenID nonces start with a UTC timestamp, e.g. 2026-11-30T14:20:01Z...
    try:
        return float(calendar.timegm(time.strptime(nonce[:20], "%Y-%m-%dT%H:%M:%SZ")))
    except ValueError:
        return None


def _hash(sid: str) -> str:
    return hashlib.sha256(sid.encode()).hexdigest()


class AuthStore:
    def __init__(self, db_path: Path | str):
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, steam_id TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS openid_nonces (nonce TEXT PRIMARY KEY, seen REAL NOT NULL);
            """)

    def verify(self, params: dict[str, str], public_url: str, state: str | None,
               ask: Verifier = ask_steam) -> str:
        """Check a Steam OpenID callback. `state` is the value from this browser's
        state cookie. Returns the SteamID64 or raises AuthError."""
        if params.get("openid.mode") == "cancel":
            raise AuthError("cancelled")
        if params.get("openid.mode") != "id_res" or params.get("openid.ns") != OPENID_NS:
            raise AuthError("not_steam", "not an OpenID response")
        if params.get("openid.op_endpoint") != STEAM_OPENID:
            raise AuthError("not_steam", "wrong OP endpoint")
        if not state:
            raise AuthError("state_mismatch", "no state cookie: sign-in was started at a different address, "
                                              "in another browser, or the cookie was dropped on the way")
        if params.get("state") != state:
            raise AuthError("state_mismatch", "state cookie does not match: the callback was reused or "
                                              "came from another sign-in")
        if params.get("openid.return_to") != return_to(public_url, state):
            raise AuthError("wrong_address", "return_to does not match CAIRN_PUBLIC_URL")
        match = CLAIMED_ID_RE.fullmatch(params.get("openid.claimed_id", ""))
        if not match or params.get("openid.identity") != params.get("openid.claimed_id"):
            raise AuthError("bad_account")
        if not REQUIRED_SIGNED <= set(params.get("openid.signed", "").split(",")):
            raise AuthError("unsigned", "required fields are not signed")
        nonce = params.get("openid.response_nonce", "")
        issued = _nonce_time(nonce)
        if issued is None or abs(time.time() - issued) > NONCE_MAX_AGE:
            raise AuthError("expired")
        with self._lock:
            if self._conn.execute("SELECT 1 FROM openid_nonces WHERE nonce = ?", (nonce,)).fetchone():
                raise AuthError("replayed")
        reply = ask({k: v for k, v in params.items() if k.startswith("openid.")})
        if not re.search(r"^is_valid\s*:\s*true\s*$", reply, re.MULTILINE):
            raise AuthError("not_confirmed")
        # Record the nonce only once Steam vouched for it; the primary key makes
        # a concurrent replay of the same response fail here.
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM openid_nonces WHERE seen < ?", (time.time() - 2 * NONCE_MAX_AGE,))
            try:
                self._conn.execute("INSERT INTO openid_nonces VALUES (?, ?)", (nonce, time.time()))
            except sqlite3.IntegrityError:
                raise AuthError("replayed") from None
        return match.group(1)

    def create_session(self, steam_id: str) -> str:
        sid = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM sessions WHERE expires < ?", (now,))
            self._conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                               (_hash(sid), steam_id, now, now + SESSION_DAYS * 86400))
        return sid

    def session_steam_id(self, sid: str | None) -> str | None:
        if not sid:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT steam_id FROM sessions WHERE id = ? AND expires > ?", (_hash(sid), time.time())
            ).fetchone()
        return row[0] if row else None

    def active_steam_ids(self) -> set[str]:
        """Accounts with a session that hasn't expired, i.e. signed in within SESSION_DAYS."""
        with self._lock:
            rows = self._conn.execute("SELECT DISTINCT steam_id FROM sessions WHERE expires > ?", (time.time(),))
            return {r[0] for r in rows}

    def end_session(self, sid: str | None) -> None:
        if sid:
            with self._lock, self._conn:
                self._conn.execute("DELETE FROM sessions WHERE id = ?", (_hash(sid),))


def profile_for(steam_id: str) -> str:
    """Progress profile name for a signed-in Steam account."""
    return f"steam-{steam_id}"


def normalise_origin(url: str) -> str:
    """scheme://host[:port] in the form browsers send in the Origin header."""
    parts = urllib.parse.urlsplit(url)
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    port = parts.port
    if port and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        return f"{scheme}://{host}:{port}"
    return f"{scheme}://{host}"
