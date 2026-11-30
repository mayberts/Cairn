"""HTTP API and static web UI."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .packs import Pack, PackStore, seed_packs
from .progress import ProgressStore, summarise

ROOT = Path(__file__).resolve().parent.parent

ProfileQ = Query("default", pattern=r"^[A-Za-z0-9_-]{1,64}$")


class FoundIn(BaseModel):
    marker: str
    found: bool


class MarkerIn(BaseModel):
    category: str
    name: str = Field(min_length=1, max_length=200)
    lat: float
    lng: float
    notes: str = Field("", max_length=4000)
    links: list[str] = Field(default_factory=list, max_length=20)
    variant: str | None = None


class MarkerPatch(BaseModel):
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
) -> FastAPI:
    # Defaults assume a source checkout; the Docker image sets all three.
    web_dir = Path(os.environ.get("CAIRN_WEB_DIR", ROOT / "web"))
    packs_dir = packs_dir or Path(os.environ.get("CAIRN_PACKS_DIR", ROOT / "packs"))
    db_path = db_path or os.environ.get("CAIRN_DB", ROOT / "data" / "cairn.db")
    if editing is None:
        editing = os.environ.get("CAIRN_EDITING", "0").lower() in ("1", "true", "yes")

    seed_dir = os.environ.get("CAIRN_SEED_PACKS_DIR")
    if seed_dir:
        seed_packs(Path(packs_dir), Path(seed_dir))
    store = PackStore(Path(packs_dir))
    progress = ProgressStore(db_path)
    app = FastAPI(title="Cairn")

    def get_pack(pack_id: str) -> Pack:
        pack = store.get(pack_id)
        if pack is None:
            raise HTTPException(404, f"no pack {pack_id!r}")
        return pack

    def require_editing() -> None:
        if not editing:
            raise HTTPException(403, "editing is disabled; set CAIRN_EDITING=1")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "packs": len(store.packs)}

    @app.get("/api/config")
    def config() -> dict:
        return {"editing": editing}

    @app.get("/api/packs")
    def list_packs() -> list[dict]:
        return [p.summary() for p in store.packs.values()]

    @app.get("/api/packs/{pack_id}")
    def pack_detail(pack_id: str) -> dict:
        return get_pack(pack_id).to_api()

    @app.get("/api/packs/{pack_id}/progress")
    def get_progress(pack_id: str, profile: str = ProfileQ) -> dict:
        pack = get_pack(pack_id)
        found = progress.found(profile, pack_id)
        return {"found": sorted(found & set(pack.markers)), "summary": summarise(pack, found)}

    @app.put("/api/packs/{pack_id}/progress")
    def set_progress(pack_id: str, body: FoundIn, profile: str = ProfileQ) -> dict:
        pack = get_pack(pack_id)
        if body.marker not in pack.tracked_keys():
            raise HTTPException(400, f"{body.marker!r} is not a trackable marker in this pack")
        progress.set_found(profile, pack_id, body.marker, body.found)
        return summarise(pack, progress.found(profile, pack_id))

    @app.delete("/api/packs/{pack_id}/progress")
    def reset_progress(pack_id: str, profile: str = ProfileQ) -> dict:
        pack = get_pack(pack_id)
        progress.reset(profile, pack_id)
        return summarise(pack, set())

    @app.post("/api/packs/{pack_id}/markers", status_code=201)
    def add_marker(pack_id: str, body: MarkerIn) -> dict:
        require_editing()
        pack = get_pack(pack_id)
        try:
            marker = store.add_marker(pack, **body.model_dump())
        except (KeyError, ValueError) as exc:
            raise HTTPException(400, str(exc).strip("'\""))
        return marker.to_api()

    @app.patch("/api/packs/{pack_id}/markers/{category}/{marker_id}")
    def edit_marker(pack_id: str, category: str, marker_id: str, body: MarkerPatch) -> dict:
        require_editing()
        pack = get_pack(pack_id)
        try:
            marker = store.update_marker(
                pack, f"{category}/{marker_id}", **body.model_dump(exclude_unset=True)
            )
        except LookupError:
            raise HTTPException(404, "no such marker")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return marker.to_api()

    @app.delete("/api/packs/{pack_id}/markers/{category}/{marker_id}", status_code=204)
    def delete_marker(pack_id: str, category: str, marker_id: str) -> None:
        require_editing()
        pack = get_pack(pack_id)
        try:
            store.delete_marker(pack, f"{category}/{marker_id}")
        except LookupError:
            raise HTTPException(404, "no such marker")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    app.mount("/", StaticFiles(directory=web_dir), name="web")
    return app
