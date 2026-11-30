"""HTTP API and static web UI."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .packs import Mode, PackStore, seed_packs, set_aside_legacy_packs
from .progress import ProgressStore, summarise
from .auth import SESSION_COOKIE, SESSION_DAYS, AuthError, AuthStore, Verifier, ask_steam, login_url, profile_for
from .steam import STEAM_ID_RE, Fetcher, SteamError, can_sync, fetch_summary, fetch_unlocked, sync_mode

log = logging.getLogger("cairn")

ROOT = Path(__file__).resolve().parent.parent

ProfileQ = Query("default", pattern=r"^[A-Za-z0-9_-]{1,64}$")


@dataclass
class User:
    profile: str  # progress profile
    steam_id: str | None
    admin: bool  # may edit shared pack data


class DoneIn(BaseModel):
    item: str
    done: bool


class SettingsIn(BaseModel):
    reveal: str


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
    admins: set[str] | None = None,
    openid_ask: Verifier = ask_steam,
    summary_fetch=fetch_summary,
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

    steam_key = steam_key if steam_key is not None else os.environ.get("STEAM_API_KEY", "").strip()
    if sync_hours is None:
        sync_hours = float(os.environ.get("CAIRN_SYNC_HOURS", "6") or 0)

    def sync_everything() -> None:
        """Background sync: every profile with a linked Steam ID, every mode that can sync."""
        for profile, steam_id in progress.profiles_with("steam_id").items():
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
        yield
        stop.set()

    app = FastAPI(title="Cairn", lifespan=lifespan)
    app.state.sync_everything = sync_everything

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
    if admins is None:
        admins = {a.strip() for a in os.environ.get("CAIRN_ADMINS", "").split(",") if a.strip()}
    public_origin = "{0.scheme}://{0.netloc}".format(urlsplit(public_url)) if public_url else ""
    secure_cookie = public_url.startswith("https://")
    accounts = AuthStore(db_path) if auth == "steam" else None
    OPEN_PATHS = {"/api/health", "/api/config"}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request.state.user = None
        if auth == "steam":
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                origin = request.headers.get("origin")
                if origin and origin != public_origin:
                    return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
            path = request.url.path
            if path.startswith("/api/") and path not in OPEN_PATHS:
                steam_id = accounts.session_steam_id(request.cookies.get(SESSION_COOKIE))
                if steam_id is None:
                    return JSONResponse({"detail": "sign in first"}, status_code=401)
                request.state.user = User(profile_for(steam_id), steam_id, steam_id in admins)
        return await call_next(request)

    def current_user(request: Request, profile: str = ProfileQ) -> User:
        if request.state.user is not None:
            return request.state.user
        return User(profile, progress.get_profile_setting(profile, "steam_id"), True)

    @app.get("/auth/steam/login")
    def steam_login() -> RedirectResponse:
        if auth != "steam":
            raise HTTPException(404, "sign-in is not enabled")
        return RedirectResponse(login_url(public_url), status_code=302)

    @app.get("/auth/steam/callback")
    def steam_callback(request: Request) -> RedirectResponse:
        if auth != "steam":
            raise HTTPException(404, "sign-in is not enabled")
        try:
            steam_id = accounts.verify(dict(request.query_params), public_url, openid_ask)
        except AuthError as exc:
            return RedirectResponse(f"/?signin_error={quote(str(exc))}", status_code=303)
        profile = profile_for(steam_id)
        # The first admin sign-in takes over progress saved before sign-in existed.
        if steam_id in admins and not progress.has_data(profile) and progress.has_data("default"):
            progress.move_profile("default", profile)
            log.warning("Moved the 'default' profile's progress to %s", profile)
        progress.set_profile_setting(profile, "steam_id", steam_id)
        if steam_key:
            for k, v in summary_fetch(steam_id, steam_key).items():
                progress.set_profile_setting(profile, k, v or None)
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(
            SESSION_COOKIE, accounts.create_session(steam_id), max_age=SESSION_DAYS * 86400,
            httponly=True, secure=secure_cookie, samesite="lax", path="/",
        )
        return resp

    @app.post("/auth/logout")
    def logout(request: Request) -> JSONResponse:
        if accounts:
            accounts.end_session(request.cookies.get(SESSION_COOKIE))
        resp = JSONResponse({"signed_in": False})
        resp.delete_cookie(SESSION_COOKIE, path="/")
        return resp

    @app.get("/auth/me")
    def me(request: Request) -> dict:
        if auth != "steam":
            return {"auth": "none", "signed_in": False}
        steam_id = accounts.session_steam_id(request.cookies.get(SESSION_COOKIE))
        if steam_id is None:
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
        return {"editing": editing, "steam": bool(steam_key), "auth": auth}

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

    @app.get("/api/games")
    def list_games() -> list[dict]:
        return [g.summary() for g in store.games.values()]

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
            "done": sorted(done & mode.tracked_keys()),
            "summary": summarise(mode, done),
            "reveal": progress.reveal(profile, mode),
            "sources": progress.sources(profile, mode),
            "steam": {
                "available": can_sync(mode),
                "last_sync": json.loads(progress.get_setting(profile, mode, "steam_last_sync") or "null"),
            },
        }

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
            raise HTTPException(502, str(exc))
        return {**result.to_api(), "summary": summarise(mode, progress.done(profile, mode)),
                "reveal": progress.reveal(profile, mode)}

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

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    app.mount("/", StaticFiles(directory=web_dir), name="web")
    return app
