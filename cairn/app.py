"""HTTP API and static web UI."""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import os
import re
import secrets
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.routing import get_route_path
from pydantic import BaseModel, Field

from .packs import Mode, PackStore, seed_packs, set_aside_legacy_packs
from .progress import BACKUP_FORMAT, NOTE_MAX, BackupError, ProgressStore, check_backup, summarise, with_needs
from .auth import (
    SESSION_DAYS, STATE_MINUTES, AuthError, AuthStore, Verifier, ask_steam, login_url, new_state, normalise_origin,
    profile_for,
)


def host_of(value: str) -> str:
    """Lower-case host[:port] without default ports, from 'host[:port]' or a URL."""
    netloc = urlsplit(value if "//" in value else "//" + value).netloc.lower()
    for default in (":443", ":80"):
        if netloc.endswith(default):
            netloc = netloc[: -len(default)]
    return netloc
from . import onedrive as od
from . import saves
from .steam import STEAM_ID_RE, Fetcher, SteamError, can_sync, fetch_summary, fetch_unlocked, sync_mode

log = logging.getLogger("cairn")

# Steam or Microsoft refused or failed. Not 502: proxies such as Cloudflare replace a 502's
# body with their own page, and the player would lose the reason.
UPSTREAM_FAILED = 424

ROOT = Path(__file__).resolve().parent.parent

ProfileQ = Query("default", pattern=r"^[A-Za-z0-9_-]{1,64}$")


@dataclass
class User:
    profile: str  # progress profile
    steam_id: str | None
    admin: bool  # may edit shared pack data


ASSET_PATH = re.compile(r"^/api/games/[^/]+/assets/")
ASSET_CACHE = "private, max-age=604800, stale-while-revalidate=86400"  # a week


@functools.lru_cache(maxsize=8)
def _locations(path: str, _mtime: int) -> dict[str, list[list[float]]]:
    """A checklist's locations file, read once per change (the mtime is part of the key)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


class DoneIn(BaseModel):
    item: str
    done: bool


class NoteIn(BaseModel):
    item: str = Field(max_length=200)
    text: str = Field(max_length=NOTE_MAX)  # empty deletes the note


class SettingsIn(BaseModel):
    reveal: str


class OneDriveLinkIn(BaseModel):
    folder: str | None = Field(None, max_length=500)  # empty: stop fetching this mode's save
    file: str | None = Field(None, max_length=200)
    tz: int | None = None  # the browser's getTimezoneOffset(), for the save's local timestamp


class ProfileIn(BaseModel):
    steam_id: str | None = None  # SteamID64; null unlinks


class MarkerIn(BaseModel):
    category: str
    map: str | None = None
    name: str = Field(min_length=1, max_length=200)
    lat: float
    lng: float
    notes: str = Field("", max_length=4000)
    links: list[str] = Field(default_factory=list, max_length=20)
    variant: str | None = None


class MarkerPatch(BaseModel):
    map: str | None = None
    name: str | None = Field(None, min_length=1, max_length=200)
    lat: float | None = None
    lng: float | None = None
    notes: str | None = Field(None, max_length=4000)
    links: list[str] | None = Field(None, max_length=20)
    variant: str | None = None


def create_app(
    packs_dir: Path | None = None,
    db_path: Path | str | None = None,
    editing: bool | None = None,
    steam_key: str | None = None,
    steam_fetch: Fetcher = fetch_unlocked,
    sync_hours: float | None = None,
    auth: str | None = None,
    public_url: str | None = None,
    admins: list[str] | set[str] | None = None,
    users: list[str] | set[str] | None = None,
    openid_ask: Verifier = ask_steam,
    summary_fetch=fetch_summary,
    onedrive_client: str | None = None,
    onedrive_tenant: str | None = None,
    onedrive_http: od.Http | None = None,
    onedrive_minutes: float | None = None,
) -> FastAPI:
    # Defaults assume a source checkout; the Docker image sets these.
    web_dir = Path(os.environ.get("CAIRN_WEB_DIR", ROOT / "web"))
    packs_dir = Path(packs_dir or os.environ.get("CAIRN_PACKS_DIR", ROOT / "packs"))
    db_path = db_path or os.environ.get("CAIRN_DB", ROOT / "data" / "cairn.db")
    if editing is None:
        editing = os.environ.get("CAIRN_EDITING", "0").lower() in ("1", "true", "yes")

    # Upgrade path from pre-format-1 packs: set them aside, seed the new
    # layout, then merge back any markers the new packs do not have.
    legacy = set_aside_legacy_packs(packs_dir)
    seed_dir = os.environ.get("CAIRN_SEED_PACKS_DIR")
    if seed_dir:
        seed_packs(packs_dir, Path(seed_dir))
    store = PackStore(packs_dir)
    if legacy:
        store.merge_legacy_markers(legacy)

    def resolve_legacy(old_id: str) -> tuple[str, str] | None:
        mode = store.resolve_previous_id(old_id)
        return (mode.game.id, mode.id) if mode else None

    progress = ProgressStore(db_path, resolve_legacy)

    def move_renamed_items() -> None:
        # Progress saved under a checklist's old id (checklist previous_ids) moves to its items.
        for mode, moves in store.moved_items():
            if n := progress.move_items(mode, moves):
                log.warning("Moved %d saved rows in %s/%s to renamed checklists", n, mode.game.id, mode.id)

    move_renamed_items()

    steam_key = steam_key if steam_key is not None else os.environ.get("STEAM_API_KEY", "").strip()
    if sync_hours is None:
        sync_hours = float(os.environ.get("CAIRN_SYNC_HOURS", "6") or 0)

    def sync_everything() -> None:
        """Background sync: every profile with a linked Steam ID, every mode that can sync.
        With sign-in on, only players with a current session (signed in within the
        last SESSION_DAYS), so people who tried Cairn once stop using API quota."""
        active = accounts.active_steam_ids() if accounts else None
        for profile, steam_id in progress.profiles_with("steam_id").items():
            if active is not None and steam_id not in active:
                continue
            for game in store.games.values():
                for mode in game.modes.values():
                    if not can_sync(mode):
                        continue
                    try:
                        result = sync_mode(progress, profile, mode, steam_id, steam_key, steam_fetch)
                        if result.added:
                            log.warning("Steam sync %s %s/%s: +%d", profile, game.id, mode.id, len(result.added))
                    except SteamError as exc:
                        log.warning("Steam sync %s %s/%s failed: %s", profile, game.id, mode.id, exc)

    # ---- OneDrive save sync (ADR 0005) ----
    onedrive_client = (onedrive_client if onedrive_client is not None
                       else os.environ.get("CAIRN_ONEDRIVE_CLIENT_ID", "")).strip()
    onedrive_tenant = (onedrive_tenant or os.environ.get("CAIRN_ONEDRIVE_TENANT", "") or "common").strip()
    if onedrive_minutes is None:
        onedrive_minutes = float(os.environ.get("CAIRN_ONEDRIVE_MINUTES", "10") or 0)
    drive = od.OneDrive(db_path, onedrive_client, onedrive_tenant, onedrive_http) if onedrive_client else None

    def find_mode(game_id: str, mode_id: str) -> Mode | None:
        game = store.games.get(game_id)
        return game.modes.get(mode_id) if game else None

    def onedrive_import(link: od.Link, mode: Mode, force: bool = False) -> dict | None:
        """Fetch a linked save and import it if it changed. None when it hadn't. Records the
        check, and raises OneDriveError or SaveError with a message for the player."""
        try:
            fetched = drive.fetch(link, saves.max_bytes(mode.save_format()), force)
            if fetched is None:
                drive.record(link)
                return None
            result = saves.import_save(progress, link.profile, mode, fetched.data, fetched.name, link.tz_offset)
        except (od.OneDriveError, saves.SaveError) as exc:
            drive.record(link, error=str(exc))
            raise
        drive.record(link, etag=fetched.etag)
        return {**result, "file": fetched.name}

    def sync_onedrive() -> None:
        """Background check of every linked save. With sign-in on, only players with a current
        session, as for Steam."""
        active = {profile_for(s) for s in accounts.active_steam_ids()} if accounts else None
        for link in drive.links():
            mode = find_mode(link.game, link.mode)
            if mode is None or not mode.save_items() or not saves.available(mode.save_format()):
                continue
            if active is not None and link.profile not in active:
                continue
            try:
                result = onedrive_import(link, mode)
                if result and result["added"]:
                    log.warning("OneDrive sync %s %s/%s: +%d", link.profile, link.game, link.mode, len(result["added"]))
            except (od.OneDriveError, saves.SaveError) as exc:
                log.warning("OneDrive sync %s %s/%s failed: %s", link.profile, link.game, link.mode, exc)
            except Exception:  # one player's bad file mustn't stop the others' syncs
                log.exception("OneDrive sync %s %s/%s failed", link.profile, link.game, link.mode)

    stop = threading.Event()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if steam_key and sync_hours > 0:
            def loop() -> None:
                # First sync a minute after start, then every sync_hours.
                wait = 60.0
                while not stop.wait(wait):
                    sync_everything()
                    wait = sync_hours * 3600
            threading.Thread(target=loop, name="steam-sync", daemon=True).start()
        if drive and onedrive_minutes > 0:
            def drive_loop() -> None:
                wait = 90.0
                while not stop.wait(wait):
                    try:
                        sync_onedrive()
                    except Exception:
                        log.exception("OneDrive sync failed")
                    wait = onedrive_minutes * 60
            threading.Thread(target=drive_loop, name="onedrive-sync", daemon=True).start()
        yield
        stop.set()

    app = FastAPI(title="Cairn", lifespan=lifespan)
    app.state.sync_everything = sync_everything
    app.state.sync_onedrive = sync_onedrive

    # ---- sign-in ----
    # "none": no accounts; progress belongs to the ?profile= query parameter
    # (single user on a trusted network). "steam": everyone signs in through
    # Steam and only sees their own progress; only admins edit pack data.
    auth = (auth or os.environ.get("CAIRN_AUTH", "none")).strip().lower()
    if auth not in ("none", "steam"):
        raise ValueError(f"CAIRN_AUTH must be 'none' or 'steam', not {auth!r}")
    public_url = (public_url or os.environ.get("CAIRN_PUBLIC_URL", "")).strip().rstrip("/")
    if auth == "steam" and not re.match(r"^https?://[^/]+(/.*)?$", public_url):
        raise ValueError("CAIRN_AUTH=steam needs CAIRN_PUBLIC_URL, the address people open Cairn at (https://...)")

    def id_list(value, env: str) -> list[str]:
        if value is None:
            value = os.environ.get(env, "").split(",")
        return [v.strip() for v in value if v and v.strip()]

    admin_list = id_list(admins, "CAIRN_ADMINS")
    admins = set(admin_list)
    owner = admin_list[0] if admin_list else None  # takes over pre-sign-in progress
    user_list = id_list(users, "CAIRN_USERS")
    anyone = "*" in user_list  # "*": any Steam account may sign in
    allowed = admins | set(user_list)
    public_origin = normalise_origin(public_url) if public_url else ""
    secure_cookie = public_url.startswith("https://")
    # __Host- cookies can't be set by sibling subdomains and must be Secure, path=/.
    SESSION_COOKIE = "__Host-cairn_session" if secure_cookie else "cairn_session"
    STATE_COOKIE = "__Host-cairn_state" if secure_cookie else "cairn_state"
    accounts = AuthStore(db_path) if auth == "steam" else None
    if auth == "steam":
        if not secure_cookie:
            log.warning("CAIRN_PUBLIC_URL is not https: sign-in cookies will be sent unencrypted")
        if not anyone and not user_list:
            log.warning("CAIRN_USERS is empty: only CAIRN_ADMINS can sign in")
    OPEN_PATHS = {"/api/health", "/api/config"}

    @app.middleware("http")
    async def cache_headers(request: Request, call_next):
        # Make browsers and CDNs (e.g. Cloudflare caches .js by default) revalidate
        # the UI on every load, and never store API or sign-in responses: a stale
        # app.js after an upgrade breaks the page.
        response = await call_next(request)
        path = get_route_path(request.scope)
        if ASSET_PATH.match(path) and response.status_code == 200:
            # Map tiles and images: a map view loads hundreds, and they don't change
            # once installed. Private, as they can sit behind sign-in.
            response.headers["Cache-Control"] = ASSET_CACHE
        elif path.startswith(("/api/", "/auth/")):
            response.headers["Cache-Control"] = "no-store"
        elif "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request.state.user = None
        if auth == "steam":
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                origin = request.headers.get("origin")
                site = request.headers.get("sec-fetch-site")
                if (origin and origin.lower() != public_origin) or site in ("cross-site", "same-site"):
                    return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
            # Match the path the router will see (without any root_path prefix).
            path = get_route_path(request.scope)
            if path.startswith("/api/") and path not in OPEN_PATHS:
                steam_id = accounts.session_steam_id(request.cookies.get(SESSION_COOKIE))
                if steam_id is None or not (anyone or steam_id in allowed):
                    return JSONResponse({"detail": "sign in first"}, status_code=401)
                request.state.user = User(profile_for(steam_id), steam_id, steam_id in admins)
        return await call_next(request)

    def current_user(request: Request, profile: str = ProfileQ) -> User:
        if auth == "steam":
            # Fail closed: only a request the guard authenticated gets a user.
            if request.state.user is None:
                raise HTTPException(401, "sign in first")
            return request.state.user
        return User(profile, progress.get_profile_setting(profile, "steam_id"), True)

    def signin_error(code: str) -> RedirectResponse:
        resp = RedirectResponse(f"/?signin_error={quote(code)}", status_code=303)
        resp.delete_cookie(STATE_COOKIE, path="/", secure=secure_cookie, httponly=True)
        return resp

    @app.get("/auth/steam/login")
    def steam_login(request: Request) -> RedirectResponse:
        if auth != "steam":
            raise HTTPException(404, "sign-in is not enabled")
        # The state cookie must be set on the host Steam will return to. If this
        # was opened on another one (LAN IP, different name), go there first.
        # Only the host is compared (TLS usually ends at the proxy, so the scheme
        # seen here is http), and only one hop is made, so a proxy that rewrites
        # Host can't cause a loop.
        seen = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
        if host_of(seen) != host_of(public_url) and request.query_params.get("hop") != "1":
            return RedirectResponse(public_url + "/auth/steam/login?hop=1", status_code=302)
        state = new_state()
        resp = RedirectResponse(login_url(public_url, state), status_code=302)
        resp.set_cookie(STATE_COOKIE, state, max_age=STATE_MINUTES * 60, httponly=True, secure=secure_cookie,
                        samesite="lax", path="/")
        return resp

    @app.get("/auth/steam/callback")
    def steam_callback(request: Request) -> RedirectResponse:
        if auth != "steam":
            raise HTTPException(404, "sign-in is not enabled")
        try:
            steam_id = accounts.verify(dict(request.query_params), public_url, request.cookies.get(STATE_COOKIE),
                                       openid_ask)
        except AuthError as exc:
            log.warning("Steam sign-in refused: %s (%s)", exc.code, exc)
            return signin_error(exc.code)
        if not (anyone or steam_id in allowed):
            log.warning("Steam sign-in refused: %s is not in CAIRN_USERS", steam_id)
            return signin_error("not_allowed")
        profile = profile_for(steam_id)
        # The owner's first sign-in takes over progress saved before sign-in existed.
        if steam_id == owner and progress.claim_profile("default", profile):
            log.warning("Moved the 'default' profile's progress to %s", profile)
        progress.set_profile_setting(profile, "steam_id", steam_id)
        if steam_key:
            for k, v in summary_fetch(steam_id, steam_key).items():
                progress.set_profile_setting(profile, k, v or None)
        resp = RedirectResponse("/", status_code=303)
        resp.delete_cookie(STATE_COOKIE, path="/", secure=secure_cookie, httponly=True)
        resp.set_cookie(
            SESSION_COOKIE, accounts.create_session(steam_id), max_age=SESSION_DAYS * 86400,
            httponly=True, secure=secure_cookie, samesite="lax", path="/",
        )
        return resp

    # ---- OneDrive sign-in (ADR 0005): Microsoft's authorization code flow with PKCE ----

    ONEDRIVE_COOKIE = "__Host-cairn_onedrive" if secure_cookie else "cairn_onedrive"
    MODE_REF = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")

    def browser_profile(request: Request) -> str | None:
        """Whose OneDrive a sign-in is for. /auth/ routes are outside the /api/ guard, so check here."""
        if auth != "steam":
            return request.query_params.get("profile") or "default"
        steam_id = accounts.session_steam_id(request.cookies.get(SESSION_COOKIE))
        return profile_for(steam_id) if steam_id and (anyone or steam_id in allowed) else None

    def onedrive_done(result: str, back: str = "") -> RedirectResponse:
        # Only fixed result codes go in the URL; Microsoft's own text goes to the log.
        resp = RedirectResponse(f"/?onedrive={quote(result)}" + (f"#{back}" if MODE_REF.match(back) else ""),
                                status_code=303)
        resp.delete_cookie(ONEDRIVE_COOKIE, path="/", secure=secure_cookie, httponly=True)
        return resp

    @app.get("/auth/onedrive/login")
    def onedrive_login(request: Request) -> RedirectResponse:
        d = need_drive()
        back = request.query_params.get("back", "")
        if public_url:
            # The state cookie must be on the host Microsoft returns to (see steam_login).
            seen = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
            if host_of(seen) != host_of(public_url) and request.query_params.get("hop") != "1":
                return RedirectResponse(f"{public_url}/auth/onedrive/login?hop=1&back={quote(back)}", status_code=302)
        profile = browser_profile(request)
        if profile is None:
            return RedirectResponse("/", status_code=303)
        base = public_url or str(request.base_url).rstrip("/")
        url, state = d.start_login(profile, base + "/auth/onedrive/callback", back if MODE_REF.match(back) else "")
        resp = RedirectResponse(url, status_code=302)
        resp.set_cookie(ONEDRIVE_COOKIE, state, max_age=od.LOGIN_MINUTES * 60, httponly=True, secure=secure_cookie,
                        samesite="lax", path="/")
        return resp

    @app.get("/auth/onedrive/callback")
    def onedrive_callback(request: Request) -> RedirectResponse:
        d = need_drive()
        q = request.query_params
        state = q.get("state", "")
        if not state or not secrets.compare_digest(state, request.cookies.get(ONEDRIVE_COOKIE, "")):
            log.warning("OneDrive sign-in refused: its state doesn't match this browser's")
            return onedrive_done("expired")
        flow = d.take_login(state)
        if flow is None:
            return onedrive_done("expired")
        back = flow["back"]
        if auth == "steam" and browser_profile(request) != flow["profile"]:
            log.warning("OneDrive sign-in refused: finished by a different Cairn account than started it")
            return onedrive_done("failed", back)
        if q.get("error"):
            reason = q.get("error_description", "")[:500]
            log.warning("OneDrive sign-in for %s refused by Microsoft: %s %s", flow["profile"], q.get("error")[:100], reason)
            code = ("tenant" if "AADSTS50059" in reason or "AADSTS50194" in reason
                    else "blocked" if "AADSTS53" in reason
                    else "declined" if q.get("error") in ("access_denied", "consent_required") else "failed")
            return onedrive_done(code, back)
        try:
            d.finish_login(flow, q.get("code", ""))
        except od.OneDriveError as exc:
            log.warning("OneDrive sign-in for %s failed: %s", flow["profile"], exc)
            return onedrive_done("failed", back)
        return onedrive_done("connected", back)

    @app.post("/auth/logout")
    def logout(request: Request) -> JSONResponse:
        if accounts:
            accounts.end_session(request.cookies.get(SESSION_COOKIE))
        resp = JSONResponse({"signed_in": False})
        resp.delete_cookie(SESSION_COOKIE, path="/", secure=secure_cookie, httponly=True)
        return resp

    @app.get("/auth/me")
    def me(request: Request) -> dict:
        if auth != "steam":
            return {"auth": "none", "signed_in": False}
        steam_id = accounts.session_steam_id(request.cookies.get(SESSION_COOKIE))
        if steam_id is None or not (anyone or steam_id in allowed):
            return {"auth": "steam", "signed_in": False}
        profile = profile_for(steam_id)
        return {
            "auth": "steam", "signed_in": True, "steam_id": steam_id, "admin": steam_id in admins,
            "name": progress.get_profile_setting(profile, "name") or steam_id,
            "avatar": progress.get_profile_setting(profile, "avatar"),
        }

    def get_mode(game_id: str, mode_id: str) -> Mode:
        mode = store.get_mode(game_id, mode_id)
        if mode is None:
            raise HTTPException(404, f"no mode {game_id}/{mode_id}")
        return mode

    def require_editing(user: User) -> None:
        if not editing:
            raise HTTPException(403, "editing is disabled; set CAIRN_EDITING=1")
        if not user.admin:
            raise HTTPException(403, "only admins can edit markers")

    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "games": len(store.games),
            "modes": sum(len(g.modes) for g in store.games.values()),
        }

    @app.get("/api/config")
    def config() -> dict:
        return {"editing": editing, "steam": bool(steam_key), "auth": auth,
                "saves": sorted(f for f in saves.READERS if saves.available(f)),
                "onedrive": drive is not None}

    @app.get("/api/profile")
    def get_profile(user: User = Depends(current_user)) -> dict:
        return {"steam_id": progress.get_profile_setting(user.profile, "steam_id")}

    @app.put("/api/profile")
    def set_profile(body: ProfileIn, user: User = Depends(current_user)) -> dict:
        if auth == "steam":
            raise HTTPException(400, "your Steam account is set by signing in")
        profile = user.profile
        steam_id = (body.steam_id or "").strip() or None
        if steam_id is not None and not STEAM_ID_RE.match(steam_id):
            raise HTTPException(400, "steam_id must be a 17-digit SteamID64 (starts 7656119)")
        progress.set_profile_setting(profile, "steam_id", steam_id)
        return {"steam_id": steam_id}

    @app.get("/api/backup")
    def download_backup(user: User = Depends(current_user)) -> Response:
        """All of the signed-in profile's progress, every game and mode, as a JSON file."""
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        body = {"cairn_backup": BACKUP_FORMAT, "exported_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                **progress.export_profile(user.profile)}
        return Response(json.dumps(body, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="cairn-backup-{now:%Y-%m-%d}.json"'})

    @app.post("/api/backup")
    async def restore_backup(request: Request, user: User = Depends(current_user)) -> dict:
        """Adds a backup file's progress to the signed-in profile; removes nothing."""
        limit = 50 * 1024 * 1024
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > limit):
            raise HTTPException(413, "that file is too big to be a Cairn backup")
        data = await request.body()
        if len(data) > limit:
            raise HTTPException(413, "that file is too big to be a Cairn backup")
        try:
            backup = check_backup(json.loads(data))
        except (ValueError, UnicodeDecodeError) as exc:  # BackupError and JSONDecodeError are ValueErrors
            raise HTTPException(400, str(exc) if isinstance(exc, BackupError) else "that file isn't a Cairn backup")
        added = progress.restore_profile(user.profile, backup)
        move_renamed_items()  # a backup from before a checklist was split
        return {"added": added, "in_file": len(backup["done"])}

    @app.get("/api/games")
    def list_games() -> list[dict]:
        return [g.summary() for g in store.games.values()]

    @app.get("/api/overview")
    def overview(user: User = Depends(current_user)) -> dict:
        """Each mode's overall progress for this profile, for the game picker: {"game/mode": {...}}."""
        out = {}
        for game in store.games.values():
            for mode in game.modes.values():
                s = summarise(mode, progress.done(user.profile, mode))
                out[f"{game.id}/{mode.id}"] = {"done": s["done"], "total": s["total"], "percent": s["percent"]}
        return out

    @app.get("/api/games/{game_id}/assets/{path:path}")
    def asset(game_id: str, path: str) -> FileResponse:
        game = store.games.get(game_id)
        if game is None:
            raise HTTPException(404, "no such game")
        base = (game.path / "assets").resolve()
        target = (base / path).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            raise HTTPException(404, "no such asset")
        return FileResponse(target)

    base = "/api/games/{game_id}/modes/{mode_id}"

    @app.get(base)
    def mode_detail(game_id: str, mode_id: str) -> dict:
        return get_mode(game_id, mode_id).to_api()

    @app.get(base + "/progress")
    def get_progress(game_id: str, mode_id: str, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        profile = user.profile
        done = progress.done(profile, mode)
        return {
            "done": sorted(with_needs(mode, done) & mode.tracked_keys()),
            "summary": summarise(mode, done),
            "reveal": progress.reveal(profile, mode),
            "sources": progress.sources(profile, mode),
            "notes": progress.notes(profile, mode),
            "steam": {
                "available": can_sync(mode),
                "last_sync": json.loads(progress.get_setting(profile, mode, "steam_last_sync") or "null"),
            },
            "save": {
                # The pack can link entries to a save file; set_up says the server has what it needs.
                "available": bool(mode.save_items()),
                "set_up": saves.available(mode.save_format()),
                # Why import can't run yet, for the UI: None when it can.
                "problem": saves.problem(mode.save_format()),
                "last_import": json.loads(progress.get_setting(profile, mode, "save_last_import") or "null"),
                "onedrive": link.to_api() if drive and (link := drive.link(profile, game_id, mode_id)) else None,
            },
        }

    @app.get(base + "/history")
    def get_history(game_id: str, mode_id: str, limit: int = 500, user: User = Depends(current_user)) -> dict:
        """When each done item was marked and by what ("user", "steam", "save"), newest first."""
        mode = get_mode(game_id, mode_id)
        tracked = mode.tracked_keys()
        rows = [r for r in progress.history(user.profile, mode) if r[0] in tracked]
        limit = max(1, min(limit, 5000))
        return {
            "total": len(rows),
            "entries": [{"item": item, "at": at, "source": source} for item, at, source in rows[:limit]],
        }

    @app.get(base + "/locations/{checklist_id}/{item_id}")
    def locations(game_id: str, mode_id: str, checklist_id: str, item_id: str,
                  user: User = Depends(current_user)) -> dict:
        """Where a checklist entry can be found (checklists/<id>.locations.json), on the mode's default map."""
        mode = get_mode(game_id, mode_id)
        checklist = mode.checklists.get(checklist_id)
        if checklist is None or checklist.locations_file is None or item_id not in checklist.located:
            raise HTTPException(404, "no locations for that entry")
        points = _locations(str(checklist.locations_file), checklist.locations_file.stat().st_mtime_ns)[item_id]
        return {"map": mode.default_map, "points": points}

    @app.get(base + "/export.csv")
    def export_csv(game_id: str, mode_id: str, user: User = Depends(current_user)) -> Response:
        """Every tracked entry in the mode, done or not, as a spreadsheet. Entries past
        the reveal level that aren't done yet are named "Hidden entry"."""
        import csv
        import io

        mode = get_mode(game_id, mode_id)
        profile = user.profile
        when = {item: (at, source) for item, at, source in progress.history(profile, mode)}
        met = with_needs(mode, set(when)) - set(when)  # done by their needs, so no date or source
        notes = progress.notes(profile, mode)
        levels = mode.spoiler_ids()
        reveal = progress.reveal(profile, mode)
        shown = levels[: levels.index(reveal) + 1] if reveal in levels else levels

        def row(key: str, kind: str, group: str, name: str, spoiler: str | None) -> list[str]:
            at, source = when.get(key, ("", ""))
            if spoiler is not None and spoiler not in shown and not at and key not in met:
                name = "Hidden entry"
            note = notes.get(key, "") if name != "Hidden entry" else ""
            done = bool(at) or key in met
            return [kind, group, name, "yes" if done else "no", at, source if source != "user" else ("you" if at else ""), note, key]

        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["type", "group", "name", "done", "done_at", "ticked_by", "my_note", "key"])
        for checklist in sorted(mode.checklists.values(), key=lambda c: (c.order, c.id)):
            for section in checklist.sections:
                for item in section.items:
                    w.writerow(row(item.key, "checklist", f"{checklist.name} / {section.name}", item.name,
                                   item.spoiler or section.spoiler))
        tracked = mode.tracked_keys()
        for marker in sorted(mode.markers.values(), key=lambda m: (m.category, m.name, m.id)):
            if marker.key in tracked:
                w.writerow(row(marker.key, "marker", mode.categories[marker.category].name, marker.name, None))
        name = f"cairn-{mode.game.id}-{mode.id}.csv"
        return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.put(base + "/progress")
    def set_progress(game_id: str, mode_id: str, body: DoneIn, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        profile = user.profile
        if body.item not in mode.tracked_keys():
            raise HTTPException(400, f"{body.item!r} is not a trackable item in this mode")
        progress.set_done(profile, mode, body.item, body.done)
        if body.done and (item := mode.checklist_items().get(body.item)):
            progress.reveal_at_least(profile, mode, item.spoiler)
        return {**summarise(mode, progress.done(profile, mode)), "reveal": progress.reveal(profile, mode)}

    @app.put(base + "/notes")
    def set_note(game_id: str, mode_id: str, body: NoteIn, user: User = Depends(current_user)) -> dict:
        """The player's own note on an entry or marker (landmarks too); empty text deletes it."""
        mode = get_mode(game_id, mode_id)
        if body.item not in mode.tracked_keys() and body.item not in {m.key for m in mode.markers.values()}:
            raise HTTPException(400, f"{body.item!r} is not an item in this mode")
        text = body.text.strip()
        progress.set_note(user.profile, mode, body.item, text)
        return {"item": body.item, "text": text}

    @app.delete(base + "/progress")
    def reset_progress(game_id: str, mode_id: str, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        profile = user.profile
        progress.reset(profile, mode)
        return {**summarise(mode, set()), "reveal": progress.reveal(profile, mode)}

    @app.put(base + "/settings")
    def set_settings(game_id: str, mode_id: str, body: SettingsIn, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        profile = user.profile
        if body.reveal not in mode.spoiler_ids():
            raise HTTPException(400, f"unknown spoiler level {body.reveal!r}")
        progress.set_setting(profile, mode, "reveal", body.reveal)
        return {"reveal": progress.reveal(profile, mode)}

    @app.post(base + "/sync/steam")
    def sync_steam(game_id: str, mode_id: str, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        profile = user.profile
        if not can_sync(mode):
            raise HTTPException(400, "this mode has no Steam achievements to sync")
        if not steam_key:
            raise HTTPException(400, "Steam sync is not set up on the server: set STEAM_API_KEY")
        steam_id = user.steam_id
        if not steam_id:
            raise HTTPException(400, "link a Steam ID first")
        try:
            result = sync_mode(progress, profile, mode, steam_id, steam_key, steam_fetch)
        except SteamError as exc:
            log.warning("Steam sync %s %s/%s failed: %s", profile, game_id, mode_id, exc)
            raise HTTPException(UPSTREAM_FAILED, str(exc))
        return {**result.to_api(), "summary": summarise(mode, progress.done(profile, mode)),
                "reveal": progress.reveal(profile, mode)}

    @app.post(base + "/sync/save")
    async def sync_save(game_id: str, mode_id: str, request: Request, user: User = Depends(current_user)) -> dict:
        """Import progress from a save file, sent as the raw request body."""
        mode = get_mode(game_id, mode_id)
        if not mode.save_items():
            raise HTTPException(400, "this mode has nothing to import from a save")
        if not saves.available(mode.save_format()):
            raise HTTPException(400, "save import is not set up on the server")
        length = request.headers.get("content-length")
        limit = saves.max_bytes(mode.save_format())
        if length is not None and (not length.isdigit() or int(length) > limit):
            raise HTTPException(413, "that file is too big to be a save")
        data = await request.body()
        if len(data) > limit:
            raise HTTPException(413, "that file is too big to be a save")
        profile = user.profile
        try:
            # The browser sends the file's name: some formats tell modes apart by it.
            # Also in the query string, in case a proxy drops the custom header.
            name = (request.headers.get("x-save-name") or request.query_params.get("name") or "")[:200]
            # The browser's time zone, so a save's local timestamp can be stored in UTC.
            tz = request.query_params.get("tz", "")
            tz_offset = int(tz) if re.fullmatch(r"-?\d{1,4}", tz) else None
            result = saves.import_save(progress, profile, mode, data, name, tz_offset)
        except saves.SaveError as exc:
            raise HTTPException(400, str(exc))
        return {**result, "summary": summarise(mode, progress.done(profile, mode)),
                "reveal": progress.reveal(profile, mode)}

    # ---- OneDrive ----

    def need_drive() -> od.OneDrive:
        if drive is None:
            raise HTTPException(400, "OneDrive sync is not set up on the server: set CAIRN_ONEDRIVE_CLIENT_ID")
        return drive

    @app.get("/api/onedrive")
    def onedrive_status(user: User = Depends(current_user)) -> dict:
        if drive is None:
            return {"enabled": False}
        return {"enabled": True, **drive.status(user.profile)}

    @app.delete("/api/onedrive")
    def onedrive_disconnect(user: User = Depends(current_user)) -> dict:
        need_drive().disconnect(user.profile)
        return drive.status(user.profile)

    @app.put(base + "/onedrive")
    def set_onedrive_link(game_id: str, mode_id: str, body: OneDriveLinkIn, user: User = Depends(current_user)) -> dict:
        mode = get_mode(game_id, mode_id)
        d = need_drive()
        if not mode.save_items():
            raise HTTPException(400, "this mode has nothing to import from a save")
        if not (body.folder or "").strip():
            d.unlink(user.profile, game_id, mode_id)
            return {"onedrive": None}
        if d.account(user.profile) is None:
            raise HTTPException(400, "connect OneDrive first")
        try:
            link = d.set_link(user.profile, game_id, mode_id, body.folder, body.file or "", body.tz)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"onedrive": link.to_api()}

    @app.post(base + "/sync/onedrive")
    def sync_onedrive_now(game_id: str, mode_id: str, user: User = Depends(current_user)) -> dict:
        """Fetch the linked save now and import it, changed or not."""
        mode = get_mode(game_id, mode_id)
        d = need_drive()
        if not saves.available(mode.save_format()):
            raise HTTPException(400, "save import is not set up on the server")
        link = d.link(user.profile, game_id, mode_id)
        if link is None:
            raise HTTPException(400, "pick a OneDrive folder and file first")
        try:
            result = onedrive_import(link, mode, force=True)
        except od.OneDriveError as exc:
            log.warning("OneDrive check %s %s/%s failed: %s", user.profile, game_id, mode_id, exc)
            raise HTTPException(UPSTREAM_FAILED, str(exc))
        except saves.SaveError as exc:
            raise HTTPException(400, str(exc))
        return {**result, "summary": summarise(mode, progress.done(user.profile, mode)),
                "reveal": progress.reveal(user.profile, mode),
                "onedrive": d.link(user.profile, game_id, mode_id).to_api()}

    @app.post(base + "/markers", status_code=201)
    def add_marker(game_id: str, mode_id: str, body: MarkerIn, user: User = Depends(current_user)) -> dict:
        require_editing(user)
        mode = get_mode(game_id, mode_id)
        try:
            marker = store.add_marker(mode, **body.model_dump())
        except (KeyError, ValueError) as exc:
            raise HTTPException(400, str(exc).strip("'\""))
        return marker.to_api()

    @app.patch(base + "/markers/{category}/{marker_id}")
    def edit_marker(
        game_id: str, mode_id: str, category: str, marker_id: str, body: MarkerPatch, user: User = Depends(current_user)
    ) -> dict:
        require_editing(user)
        mode = get_mode(game_id, mode_id)
        try:
            marker = store.update_marker(
                mode, f"marker:{category}/{marker_id}", **body.model_dump(exclude_unset=True)
            )
        except LookupError:
            raise HTTPException(404, "no such marker")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return marker.to_api()

    @app.delete(base + "/markers/{category}/{marker_id}", status_code=204)
    def delete_marker(
        game_id: str, mode_id: str, category: str, marker_id: str, user: User = Depends(current_user)
    ) -> None:
        require_editing(user)
        mode = get_mode(game_id, mode_id)
        try:
            store.delete_marker(mode, f"marker:{category}/{marker_id}")
        except LookupError:
            raise HTTPException(404, "no such marker")

    def asset_version() -> str:
        """Short hash of the UI files, so their URLs change whenever they do."""
        digest = hashlib.sha256()
        for name in ("app.js", "style.css"):
            digest.update((web_dir / name).read_bytes())
        return digest.hexdigest()[:12]

    def index_html() -> str:
        # Versioned URLs: a CDN or browser that cached an old app.js (before
        # Cache-Control headers existed) can't serve it for the new address.
        v = asset_version()
        html = (web_dir / "index.html").read_text(encoding="utf-8")
        return html.replace('href="style.css"', f'href="style.css?v={v}"').replace(
            'src="app.js"', f'src="app.js?v={v}"')

    @app.get("/")
    def index() -> HTMLResponse:
        return HTMLResponse(index_html())

    app.mount("/", StaticFiles(directory=web_dir), name="web")
    return app
