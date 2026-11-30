"""Game packs: the data that describes one game (or game mode) for Cairn.

A pack is a directory:

    packs/<pack-id>/
        pack.yaml               game metadata, map config, categories
        markers/<category>.yaml list of markers in that category

The app is a generic renderer over packs, so supporting a new game means
adding a pack, not changing code. See docs/pack-format.md.
"""

from __future__ import annotations

import re
import shutil
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

MARKER_FILE_HEADER = (
    "# Managed by Cairn. Safe to edit by hand, but comments are not preserved\n"
    "# when markers are added or changed from the app.\n"
)


class PackError(ValueError):
    """A pack failed to load. `problems` lists every validation failure found."""

    def __init__(self, pack_path: Path, problems: list[str]):
        self.pack_path = pack_path
        self.problems = problems
        super().__init__(f"{pack_path}: " + "; ".join(problems))


@dataclass
class Category:
    id: str
    name: str
    group: str = "Other"
    colour: str = "#888888"
    # Untracked categories (towns, fast travel) are landmarks: shown on the
    # map but not counted towards progress and not toggleable as found.
    tracked: bool = True
    # How many exist in the game, when known. Lets progress read "3 / 30"
    # even before every marker has been placed.
    expected_total: int | None = None
    description: str = ""


@dataclass
class Marker:
    id: str
    category: str
    name: str
    lat: float
    lng: float
    notes: str = ""
    links: list[str] = field(default_factory=list)
    variant: str | None = None

    @property
    def key(self) -> str:
        return f"{self.category}/{self.id}"

    def to_yaml(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "name": self.name, "pos": [self.lat, self.lng]}
        if self.notes:
            out["notes"] = self.notes
        if self.links:
            out["links"] = list(self.links)
        if self.variant is not None:
            out["variant"] = self.variant
        return out

    def to_api(self) -> dict[str, Any]:
        d = asdict(self)
        d["key"] = self.key
        return d


@dataclass
class Pack:
    id: str
    path: Path
    meta: dict[str, Any]
    categories: dict[str, Category]
    markers: dict[str, Marker]  # by key

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "game": self.meta["game"],
            "mode": self.meta.get("mode"),
        }

    def to_api(self) -> dict[str, Any]:
        return {
            **self.summary(),
            "platforms": self.meta.get("platforms", {}),
            "map": self.meta["map"],
            "sources": self.meta.get("sources", []),
            "variant": self.meta.get("variant"),
            "categories": [asdict(c) for c in self.categories.values()],
            "markers": [m.to_api() for m in self.markers.values()],
        }

    def tracked_keys(self) -> set[str]:
        return {k for k, m in self.markers.items() if self.categories[m.category].tracked}


def _read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _is_pos(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    )


def load_pack(path: Path) -> Pack:
    """Load and validate one pack directory. Raises PackError listing all problems."""
    problems: list[str] = []
    pack_file = path / "pack.yaml"
    if not pack_file.is_file():
        raise PackError(path, ["missing pack.yaml"])
    meta = _read_yaml(pack_file) or {}
    if not isinstance(meta, dict):
        raise PackError(path, ["pack.yaml must be a mapping"])

    pack_id = meta.get("id")
    if not isinstance(pack_id, str) or not ID_RE.match(pack_id):
        problems.append(f"invalid pack id {pack_id!r}")
    elif pack_id != path.name:
        problems.append(f"pack id {pack_id!r} does not match directory name {path.name!r}")
    if not isinstance(meta.get("game"), str):
        problems.append("missing 'game' name")

    map_cfg = meta.get("map")
    if not isinstance(map_cfg, dict):
        problems.append("missing 'map' section")
        map_cfg = {}
    else:
        if not isinstance(map_cfg.get("tiles", {}).get("url"), str):
            problems.append("map.tiles.url is required")
        for key in ("center",):
            if not _is_pos(map_cfg.get(key)):
                problems.append(f"map.{key} must be [lat, lng]")
        bounds = map_cfg.get("bounds")
        if not (isinstance(bounds, list) and len(bounds) == 2 and all(_is_pos(b) for b in bounds)):
            problems.append("map.bounds must be [[lat, lng], [lat, lng]]")

    variant_values: set[str] | None = None
    variant = meta.get("variant")
    if variant is not None:
        values = variant.get("values") if isinstance(variant, dict) else None
        if not isinstance(values, list) or not values:
            problems.append("variant.values must be a non-empty list")
        else:
            variant["values"] = [str(v) for v in values]
            variant_values = set(variant["values"])

    categories: dict[str, Category] = {}
    for i, raw in enumerate(meta.get("categories") or []):
        if not isinstance(raw, dict):
            problems.append(f"categories[{i}] must be a mapping")
            continue
        try:
            cat = Category(**raw)
        except TypeError as exc:
            problems.append(f"categories[{i}]: {exc}")
            continue
        if not ID_RE.match(str(cat.id)):
            problems.append(f"invalid category id {cat.id!r}")
        elif cat.id in categories:
            problems.append(f"duplicate category id {cat.id!r}")
        else:
            categories[cat.id] = cat
    if not categories:
        problems.append("pack declares no categories")

    markers: dict[str, Marker] = {}
    markers_dir = path / "markers"
    if markers_dir.is_dir():
        for mfile in sorted(markers_dir.glob("*.yaml")):
            cat_id = mfile.stem
            if cat_id not in categories:
                problems.append(f"markers/{mfile.name}: no category {cat_id!r} in pack.yaml")
                continue
            entries = _read_yaml(mfile) or []
            if not isinstance(entries, list):
                problems.append(f"markers/{mfile.name}: must be a list")
                continue
            for j, raw in enumerate(entries):
                where = f"markers/{mfile.name}[{j}]"
                if not isinstance(raw, dict):
                    problems.append(f"{where}: must be a mapping")
                    continue
                mid = raw.get("id")
                if not isinstance(mid, str) or not ID_RE.match(mid):
                    problems.append(f"{where}: invalid id {mid!r}")
                    continue
                if not _is_pos(raw.get("pos")):
                    problems.append(f"{where}: pos must be [lat, lng]")
                    continue
                var = raw.get("variant")
                if var is not None:
                    var = str(var)
                    if variant_values is None or var not in variant_values:
                        problems.append(f"{where}: unknown variant {var!r}")
                        continue
                marker = Marker(
                    id=mid,
                    category=cat_id,
                    name=str(raw.get("name") or mid),
                    lat=float(raw["pos"][0]),
                    lng=float(raw["pos"][1]),
                    notes=str(raw.get("notes") or ""),
                    links=[str(u) for u in raw.get("links") or []],
                    variant=var,
                )
                if marker.key in markers:
                    problems.append(f"{where}: duplicate id {mid!r}")
                    continue
                markers[marker.key] = marker

    if problems:
        raise PackError(path, problems)
    return Pack(id=pack_id, path=path, meta=meta, categories=categories, markers=markers)


def seed_packs(target: Path, seed: Path) -> list[str]:
    """Copy each pack in `seed` that `target` does not have yet. Returns the ids copied.

    The Docker image ships its packs in a read-only location and seeds them into
    the data volume on start, so markers placed in the app persist across
    upgrades. Packs already in the volume are never overwritten.
    """
    target.mkdir(parents=True, exist_ok=True)
    copied = []
    if not seed.is_dir() or seed.resolve() == target.resolve():
        return copied
    for src in sorted(p for p in seed.iterdir() if p.is_dir()):
        dest = target / src.name
        if not dest.exists():
            shutil.copytree(src, dest)
            copied.append(src.name)
    return copied


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "marker"


class PackStore:
    """All packs under a directory, plus marker editing that writes back to YAML."""

    def __init__(self, root: Path):
        self.root = root
        self._lock = threading.Lock()
        self.packs: dict[str, Pack] = {}
        self.reload()

    def reload(self) -> None:
        packs = {}
        for d in sorted(p for p in self.root.iterdir() if p.is_dir()):
            pack = load_pack(d)
            packs[pack.id] = pack
        self.packs = packs

    def get(self, pack_id: str) -> Pack | None:
        return self.packs.get(pack_id)

    def _write_category(self, pack: Pack, category: str) -> None:
        markers = [m.to_yaml() for m in pack.markers.values() if m.category == category]
        out = pack.path / "markers" / f"{category}.yaml"
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(".yaml.tmp")
        tmp.write_text(
            MARKER_FILE_HEADER
            + yaml.safe_dump(markers, sort_keys=False, allow_unicode=True, width=100, default_flow_style=None),
            encoding="utf-8",
        )
        tmp.replace(out)

    def _check(self, pack: Pack, category: str, lat: float, lng: float, variant: str | None) -> None:
        if category not in pack.categories:
            raise KeyError(f"unknown category {category!r}")
        variant_cfg = pack.meta.get("variant")
        if variant is not None and (not variant_cfg or variant not in variant_cfg["values"]):
            raise ValueError(f"unknown variant {variant!r}")
        (s, w), (n, e) = pack.meta["map"]["bounds"]
        if not (s <= lat <= n and w <= lng <= e):
            raise ValueError("position is outside the map bounds")

    def add_marker(
        self,
        pack: Pack,
        *,
        category: str,
        name: str,
        lat: float,
        lng: float,
        notes: str = "",
        links: list[str] | None = None,
        variant: str | None = None,
    ) -> Marker:
        with self._lock:
            self._check(pack, category, lat, lng, variant)
            base = slugify(name)
            mid, n = base, 2
            while f"{category}/{mid}" in pack.markers:
                mid, n = f"{base}-{n}", n + 1
            marker = Marker(mid, category, name, lat, lng, notes, links or [], variant)
            pack.markers[marker.key] = marker
            self._write_category(pack, category)
            return marker

    def update_marker(self, pack: Pack, key: str, **changes: Any) -> Marker:
        with self._lock:
            marker = pack.markers.get(key)
            if marker is None:
                raise LookupError(key)
            lat = changes.get("lat", marker.lat)
            lng = changes.get("lng", marker.lng)
            variant = changes.get("variant", marker.variant)
            self._check(pack, marker.category, lat, lng, variant)
            for field_name in ("name", "lat", "lng", "notes", "links", "variant"):
                if field_name in changes and changes[field_name] is not None:
                    setattr(marker, field_name, changes[field_name])
            self._write_category(pack, marker.category)
            return marker

    def delete_marker(self, pack: Pack, key: str) -> None:
        with self._lock:
            marker = pack.markers.pop(key, None)
            if marker is None:
                raise LookupError(key)
            self._write_category(pack, marker.category)
