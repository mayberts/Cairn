"""Fetch save files from the player's OneDrive (Microsoft Graph), so imports happen without uploads.

The server owner registers an app in Microsoft Entra (public client, delegated Files.Read and
offline_access, "Allow public client flows" on) and sets CAIRN_ONEDRIVE_CLIENT_ID, plus
CAIRN_ONEDRIVE_TENANT for a single-tenant app. Each player then:

1. Connects: Cairn starts the OAuth 2.0 device code flow and shows a code; the player enters it
   at Microsoft's sign-in page on any device. The browser polls Cairn, which asks Microsoft's
   token endpoint until the player has signed in. No redirect URL, so nothing about Cairn's own
   address has to be registered with Microsoft.
2. Picks a folder and a file name per mode, e.g. "Documents/Rockstar Games/Red Dead Redemption 2/
   Profiles/3675CD0A" and "SRDR30015". A name with * or ? picks the newest matching file.

The refresh token is the only long-lived secret. It's stored encrypted (Fernet) under a key from
CAIRN_SECRET_KEY, or else a key file generated next to the database. Tokens live in their own
tables, so profile backups never contain them. Access tokens stay in memory.

A background loop checks each linked file's eTag every CAIRN_ONEDRIVE_MINUTES and downloads it
only when it changed; the import itself is the ordinary save import (only adds, ADR 0003).
See docs/adr/0005-onedrive-save-sync.md.
"""

from __future__ import annotations

import base64
import fnmatch
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = "Files.Read offline_access"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
FILE_RE = re.compile(r"^[^/\\:<>\"|]{1,200}$")
TENANT_RE = re.compile(r"^[A-Za-z0-9.-]{1,100}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS onedrive_accounts (
    profile      TEXT PRIMARY KEY,
    token        TEXT NOT NULL,
    account      TEXT NOT NULL DEFAULT '',
    connected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    error        TEXT
);
CREATE TABLE IF NOT EXISTS onedrive_links (
    profile    TEXT NOT NULL,
    game       TEXT NOT NULL,
    mode       TEXT NOT NULL,
    folder     TEXT NOT NULL,
    file       TEXT NOT NULL,
    tz_offset  INTEGER,
    etag       TEXT,
    checked_at TEXT,
    error      TEXT,
    PRIMARY KEY (profile, game, mode)
);
"""


class OneDriveError(Exception):
    """Microsoft refused or failed. `code` is the OAuth error code where there is one; the
    message is safe to show the player."""

    def __init__(self, message: str, code: str = ""):
        self.code = code
        super().__init__(message)


class Http:
    """The three kinds of request Cairn makes, over the standard library. Tests swap in a fake."""

    def post_form(self, url: str, form: dict[str, str]) -> dict:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                     headers={"Accept": "application/json"})
        return self._json(req)

    def get_json(self, url: str, token: str) -> dict:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        return self._json(req)

    def get_bytes(self, url: str, limit: int, token: str | None = None) -> bytes:
        # A Graph download URL is pre-authenticated and short-lived: no Authorization header.
        # Graph's /content needs the token but redirects to such a URL; an unredirected header
        # keeps the token from following the redirect to the storage host.
        req = urllib.request.Request(url)
        if token:
            req.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read(limit + 1)
        except (urllib.error.URLError, TimeoutError) as exc:
            raise OneDriveError(f"could not download the save from OneDrive: {exc}") from exc
        if len(data) > limit:
            raise OneDriveError("that file is too big to be a save")
        return data

    @staticmethod
    def _json(req: urllib.request.Request) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read())
            except ValueError:
                body = {}
            err = body.get("error")
            if isinstance(err, dict):  # Graph: {"error": {"code": ..., "message": ...}}
                raise OneDriveError(err.get("message") or f"OneDrive said {exc.code}", err.get("code", "")) from exc
            if isinstance(err, str):  # OAuth: {"error": "authorization_pending", ...}
                raise OneDriveError(body.get("error_description", err).split("\r\n")[0], err) from exc
            raise OneDriveError(f"Microsoft said {exc.code} {exc.reason} for {req.full_url.split('?')[0]}",
                                str(exc.code)) from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise OneDriveError(f"could not reach Microsoft: {exc}") from exc


def clean_folder(folder: str) -> str:
    """A OneDrive folder path relative to the drive root, without leading or trailing slashes."""
    parts = [p.strip() for p in folder.replace("\\", "/").split("/") if p.strip()]
    if any(p in (".", "..") for p in parts) or len("/".join(parts)) > 400:
        raise ValueError("folder must be a path inside your OneDrive, like Documents/Rockstar Games")
    return "/".join(parts)


def item_url(path: str, suffix: str = "") -> str:
    """Graph's path-based address for a drive item: /me/drive/root:/a/b[:/children]."""
    quoted = "/".join(urllib.parse.quote(p, safe="") for p in path.split("/") if p)
    return f"{GRAPH}/me/drive/root:/{quoted}" + (f":/{suffix}" if suffix else "")


def secret_key(db_path: Path | str) -> bytes:
    """The Fernet key for stored refresh tokens: from CAIRN_SECRET_KEY if set, else a key file
    created next to the database (readable by the server's user only)."""
    configured = os.environ.get("CAIRN_SECRET_KEY", "").strip()
    if configured:
        return base64.urlsafe_b64encode(hashlib.sha256(configured.encode()).digest())
    if str(db_path) == ":memory:":
        return Fernet.generate_key()
    path = Path(db_path).with_name("cairn-secret.key")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes().strip()
    key = Fernet.generate_key()
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


@dataclass
class Link:
    profile: str
    game: str
    mode: str
    folder: str
    file: str
    tz_offset: int | None
    etag: str | None
    checked_at: str | None
    error: str | None

    def to_api(self) -> dict:
        return {"folder": self.folder, "file": self.file, "checked_at": self.checked_at, "error": self.error}


@dataclass
class Fetched:
    data: bytes
    name: str
    etag: str


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class OneDrive:
    def __init__(self, db_path: Path | str, client_id: str, tenant: str = "common", http: Http | None = None,
                 key: bytes | None = None):
        if not TENANT_RE.match(tenant):
            raise ValueError("CAIRN_ONEDRIVE_TENANT must be a tenant id, a domain, or common/organizations/consumers")
        self.client_id = client_id
        self.tenant = tenant
        self.http = http or Http()
        self._fernet = Fernet(key or secret_key(db_path))
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
        self._lock = threading.Lock()
        self._pending: dict[str, dict] = {}  # profile -> device code flow in progress
        self._access: dict[str, tuple[str, float]] = {}  # profile -> (access token, expires at)
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)

    # ---- signing in ----

    def _endpoint(self, name: str) -> str:
        return f"{LOGIN}/{self.tenant}/oauth2/v2.0/{name}"

    def start_login(self, profile: str) -> dict:
        try:
            r = self.http.post_form(self._endpoint("devicecode"), {"client_id": self.client_id, "scope": SCOPES})
        except OneDriveError as exc:
            if "AADSTS50059" in str(exc) and self.tenant in ("common", "organizations", "consumers"):
                # A single-tenant app can't sign in through the shared endpoints.
                raise OneDriveError("the Microsoft app only accepts its own organisation's accounts: set "
                                    "CAIRN_ONEDRIVE_TENANT to its Directory (tenant) ID and restart Cairn",
                                    exc.code) from exc
            raise
        if not r.get("device_code") or not r.get("user_code"):
            raise OneDriveError("Microsoft didn't start the sign-in")
        expires = time.time() + int(r.get("expires_in", 900))
        interval = max(0, int(r.get("interval", 5)))
        with self._lock:
            self._pending[profile] = {"device_code": r["device_code"], "expires": expires, "interval": interval,
                                      "next": 0.0}
        return {"user_code": r["user_code"], "verification_uri": r.get("verification_uri", "https://microsoft.com/devicelogin"),
                "expires_in": int(expires - time.time()), "interval": interval}

    def poll_login(self, profile: str) -> str:
        """One check on a sign-in in progress: "pending", "connected", "expired" or "declined"."""
        with self._lock:
            flow = self._pending.get(profile)
            if flow is None:
                return "connected" if self.account(profile) else "expired"
            if time.time() > flow["expires"]:
                del self._pending[profile]
                return "expired"
            if time.time() < flow["next"]:  # the browser polls faster than Microsoft allows
                return "pending"
            flow["next"] = time.time() + flow["interval"]
        try:
            r = self.http.post_form(self._endpoint("token"), {
                "grant_type": DEVICE_GRANT, "client_id": self.client_id, "device_code": flow["device_code"]})
        except OneDriveError as exc:
            if exc.code == "authorization_pending":
                return "pending"
            if exc.code == "slow_down":  # RFC 8628; Microsoft doesn't document it, but costs nothing
                flow["interval"] += 5
                return "pending"
            with self._lock:
                self._pending.pop(profile, None)
            if exc.code in ("authorization_declined", "access_denied"):
                return "declined"
            if exc.code in ("expired_token", "bad_verification_code"):
                return "expired"
            raise
        with self._lock:
            self._pending.pop(profile, None)
        self._store_tokens(profile, r)
        self._name_account(profile)
        return "connected"

    def _store_tokens(self, profile: str, r: dict) -> None:
        if not r.get("refresh_token") or not r.get("access_token"):
            raise OneDriveError("Microsoft gave no refresh token: is offline_access granted to the app?")
        token = self._fernet.encrypt(r["refresh_token"].encode()).decode()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO onedrive_accounts (profile, token) VALUES (?, ?) ON CONFLICT (profile)"
                " DO UPDATE SET token = excluded.token, error = NULL", (profile, token))
            self._access[profile] = (r["access_token"], time.time() + int(r.get("expires_in", 3600)) - 120)

    def _name_account(self, profile: str) -> None:
        # Files.Read can read the drive's owner, so no User.Read scope is needed for a name.
        try:
            owner = self.http.get_json(f"{GRAPH}/me/drive?$select=owner", self.access_token(profile))
            name = (owner.get("owner", {}).get("user", {}).get("displayName") or "")[:200]
        except OneDriveError:
            name = ""
        with self._lock, self._conn:
            self._conn.execute("UPDATE onedrive_accounts SET account = ? WHERE profile = ?", (name, profile))

    def access_token(self, profile: str) -> str:
        with self._lock:
            cached = self._access.get(profile)
            if cached and cached[1] > time.time():
                return cached[0]
            row = self._conn.execute("SELECT token FROM onedrive_accounts WHERE profile = ?", (profile,)).fetchone()
        if row is None:
            raise OneDriveError("connect OneDrive first", "not_connected")
        try:
            refresh = self._fernet.decrypt(row[0].encode()).decode()
        except InvalidToken:
            self._mark_account(profile, "the stored sign-in can't be read (was CAIRN_SECRET_KEY changed?): connect again")
            raise OneDriveError("the stored OneDrive sign-in can't be read: connect OneDrive again", "invalid_grant")
        try:
            r = self.http.post_form(self._endpoint("token"), {
                "grant_type": "refresh_token", "client_id": self.client_id, "refresh_token": refresh, "scope": SCOPES})
        except OneDriveError as exc:
            if exc.code in ("invalid_grant", "interaction_required"):
                self._mark_account(profile, "Microsoft ended the sign-in: connect OneDrive again")
                raise OneDriveError("Microsoft ended the OneDrive sign-in: connect OneDrive again", exc.code) from exc
            raise
        if not r.get("refresh_token"):
            r["refresh_token"] = refresh  # Microsoft usually rotates it, but may not
        self._store_tokens(profile, r)
        return r["access_token"]

    def _mark_account(self, profile: str, error: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE onedrive_accounts SET error = ? WHERE profile = ?", (error, profile))

    def account(self, profile: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT account, connected_at, error FROM onedrive_accounts WHERE profile = ?",
                                     (profile,)).fetchone()
        return {"name": row[0], "connected_at": row[1], "error": row[2]} if row else None

    def status(self, profile: str) -> dict:
        with self._lock:
            pending = profile in self._pending and self._pending[profile]["expires"] > time.time()
        return {"connected": self.account(profile) is not None, "account": self.account(profile), "pending": pending}

    def disconnect(self, profile: str) -> None:
        """Forget the sign-in and every linked file. (The player can also revoke Cairn's access
        at https://myaccount.microsoft.com or https://account.live.com/consent/Manage.)"""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM onedrive_accounts WHERE profile = ?", (profile,))
            self._conn.execute("DELETE FROM onedrive_links WHERE profile = ?", (profile,))
            self._pending.pop(profile, None)
            self._access.pop(profile, None)

    # ---- linked files ----

    def link(self, profile: str, game: str, mode: str) -> Link | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT profile, game, mode, folder, file, tz_offset, etag, checked_at, error FROM onedrive_links"
                " WHERE profile = ? AND game = ? AND mode = ?", (profile, game, mode)).fetchone()
        return Link(*row) if row else None

    def links(self) -> list[Link]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT profile, game, mode, folder, file, tz_offset, etag, checked_at, error FROM onedrive_links"
                " ORDER BY profile, game, mode").fetchall()
        return [Link(*r) for r in rows]

    def set_link(self, profile: str, game: str, mode: str, folder: str, file: str, tz_offset: int | None) -> Link:
        folder = clean_folder(folder)
        file = file.strip()
        if not folder:
            raise ValueError("folder can't be empty")
        if not FILE_RE.match(file):
            raise ValueError("file must be a file name like SRDR30015, or a pattern like SRDR3* for the newest")
        if tz_offset is not None and abs(tz_offset) > 14 * 60:
            tz_offset = None
        with self._lock, self._conn:
            # A new folder or file starts afresh: the next check imports whatever is there.
            self._conn.execute(
                "INSERT INTO onedrive_links (profile, game, mode, folder, file, tz_offset) VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (profile, game, mode) DO UPDATE SET folder = excluded.folder, file = excluded.file,"
                " tz_offset = excluded.tz_offset, etag = NULL, checked_at = NULL, error = NULL",
                (profile, game, mode, folder, file, tz_offset))
        return self.link(profile, game, mode)

    def unlink(self, profile: str, game: str, mode: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM onedrive_links WHERE profile = ? AND game = ? AND mode = ?",
                               (profile, game, mode))

    def record(self, link: Link, etag: str | None = None, error: str | None = None) -> None:
        """Note a check: the eTag imported (kept when None), or why it failed."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE onedrive_links SET etag = COALESCE(?, etag), checked_at = ?, error = ?"
                " WHERE profile = ? AND game = ? AND mode = ?",
                (etag, now(), error, link.profile, link.game, link.mode))

    def fetch(self, link: Link, limit: int, force: bool = False) -> Fetched | None:
        """Download the linked file if it changed since the last import (or always, with force).
        None when it hasn't changed."""
        token = self.access_token(link.profile)
        if any(c in link.file for c in "*?["):
            item = self._newest(token, link)
        else:
            item = self._item(token, f"{link.folder}/{link.file}", f"{link.file} isn't in {link.folder}")
        etag = item.get("eTag") or item.get("cTag") or ""
        if not force and etag and etag == link.etag:
            return None
        if "file" not in item:
            raise OneDriveError(f"{item.get('name', link.file)} is a folder, not a save")
        if int(item.get("size") or 0) > limit:
            raise OneDriveError("that file is too big to be a save")
        url = item.get("@microsoft.graph.downloadUrl")
        if url:
            data = self.http.get_bytes(url, limit)
        else:  # Graph doesn't promise the annotation (a children listing leaves it out): use /content
            data = self.http.get_bytes(item_url(f"{link.folder}/{item['name']}", "content"), limit, token)
        return Fetched(data, item["name"], etag)

    def _item(self, token: str, path: str, missing: str) -> dict:
        try:
            return self.http.get_json(item_url(path), token)
        except OneDriveError as exc:
            if exc.code in ("itemNotFound", "404"):
                raise OneDriveError(missing, "itemNotFound") from exc
            raise

    def _newest(self, token: str, link: Link) -> dict:
        url = item_url(link.folder, "children") + "?$top=999"
        files = []
        while url:
            try:
                page = self.http.get_json(url, token)
            except OneDriveError as exc:
                if exc.code in ("itemNotFound", "404"):
                    raise OneDriveError(f"there's no folder {link.folder} in your OneDrive", "itemNotFound") from exc
                raise
            files += [i for i in page.get("value", []) if "file" in i and fnmatch.fnmatchcase(i["name"], link.file)]
            next_url = page.get("@odata.nextLink")
            url = next_url if isinstance(next_url, str) and next_url.startswith(GRAPH + "/") else None
        if not files:
            raise OneDriveError(f"no file in {link.folder} matches {link.file}", "itemNotFound")
        return max(files, key=lambda i: (i.get("lastModifiedDateTime", ""), i["name"]))
