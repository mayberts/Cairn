"""Game packs: the data that describes one game for Cairn.

A game pack is a directory:

    packs/<game-id>/
        game.yaml                         format version, name, platforms, maps
        assets/                           optional files served to the UI (map images)
        <mode-id>/
            mode.yaml                     categories and options for this mode
            markers/<category-id>.yaml    markers in that category

A game has one or more modes (RDR2 story and Online; a game without modes
just has one). Progress is tracked per mode. The app is a generic renderer
over packs, so supporting a new game means adding a pack, not changing code.
See docs/pack-format.md.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger("cairn")

FORMAT_VERSION = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

MARKER_FILE_HEADER = (
    "# Managed by Cairn. Safe to edit by hand, but comments are not preserved\n"
    "# when markers are added or changed from the app.\n"
)


class PackError(ValueError):
    """A game pack failed to load. `problems` lists every validation failure found."""

    def __init__(self, path: Path, problems: list[str]):
        self.path = path
        self.problems = problems
        super().__init__(f"{path}: " + "; ".join(problems))


@dataclass
class MapDef:
    """One map of a game: a tile pyramid or a single image, in Leaflet CRS.Simple units."""

    id: str
    name: str
    kind: str  # "tiles" or "image"
    url: str  # tile URL template, or image URL (absolute, or resolved from assets/)
    bounds: list[list[float]]  # pan limit, and where markers may be placed
    center: list[float]
    zoom: float
    min_zoom: float
    max_zoom: float
    attribution: str = ""
    tile_bounds: list[list[float]] | None = None  # tiles only: area that has tiles
    # other looks for the same map, picked in the UI ({id, name, url, attribution, background,
    # max_zoom, default}); on an image map, a style is a tile pyramid over the image's pixels
    styles: list[dict[str, Any]] = field(default_factory=list)
    metres_per_unit: float | None = None  # the game world's size: how far one map unit is, when known

    def contains(self, lat: float, lng: float) -> bool:
        (s, w), (n, e) = self.bounds
        return s <= lat <= n and w <= lng <= e


@dataclass
class Category:
    id: str
    name: str
    group: str = "Other"
    colour: str = "#888888"
    # Untracked categories (towns, fast travel) are landmarks: shown on the
    # map but not counted towards progress and not markable as done.
    tracked: bool = True
    # How many exist in the game, when known. Lets progress read "3 / 30"
    # even before every marker has been placed.
    expected_total: int | None = None
    description: str = ""
    # Whether the category is on the map until the player changes it. Dense
    # layers (such as picking spots) can start hidden.
    shown: bool = True
    # The pin's icon when zoomed in: a name from web/icons.js ("chest", "bone"); none, a plain dot.
    icon: str | None = None


@dataclass
class Marker:
    id: str
    category: str
    map: str
    name: str
    lat: float
    lng: float
    notes: str = ""
    links: list[str] = field(default_factory=list)
    variant: str | None = None
    # Save-file fact that marks this marker done when a save is imported, as on checklist
    # entries. It comes with the pack; the app never edits it.
    save: str | None = None
    # In a category a checklist owns, the entry this pin is, when that isn't its id: several
    # pins can be one entry (a book with copies in several places). Comes with the pack.
    item: str | None = None

    @property
    def key(self) -> str:
        """Progress key. Item types share one key space, so each has a prefix."""
        return f"marker:{self.category}/{self.id}"

    @property
    def implies(self) -> list[str]:
        return []

    def to_yaml(self, default_map: str) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "name": self.name}
        if self.map != default_map:
            out["map"] = self.map
        out["pos"] = [self.lat, self.lng]
        if self.notes:
            out["notes"] = self.notes
        if self.links:
            out["links"] = list(self.links)
        if self.variant is not None:
            out["variant"] = self.variant
        if self.save:
            out["save"] = self.save
        if self.item:
            out["item"] = self.item
        return out

    def to_api(self) -> dict[str, Any]:
        return {**asdict(self), "key": self.key}


@dataclass
class ChecklistItem:
    id: str
    checklist: str
    section: str
    name: str
    spoiler: str | None = None  # spoiler level id; None = never hidden
    notes: str = ""
    links: list[str] = field(default_factory=list)
    # Platform achievement that marks this entry done when synced, e.g. Steam's API name.
    steam: str | None = None
    # Save-file fact that marks this entry done when a save is imported, e.g. "mission:6".
    # What facts exist depends on the game's save format (platforms.save in game.yaml).
    save: str | None = None
    # Other item keys that are certainly done once this one is.
    implies: list[str] = field(default_factory=list)
    # Like a hidden achievement: name and notes are hidden until done.
    secret: bool = False
    # Done once enough of other entries are: (item keys, how many). The YAML names a
    # checklist ("checklist:animals"), a map category ("category:graves") or a list of
    # keys; the loader resolves it to keys. Ticking by hand still works.
    needs: tuple[list[str], int] | None = None
    # The YAML's needs, until the loader resolves it once markers are loaded.
    needs_raw: Any = None

    @property
    def key(self) -> str:
        return f"check:{self.checklist}/{self.id}"

    def to_api(self) -> dict[str, Any]:
        return {
            "id": self.id, "key": self.key, "name": self.name, "spoiler": self.spoiler,
            "notes": self.notes, "links": self.links, "steam": self.steam, "save": self.save, "secret": self.secret,
            "needs": {"count": self.needs[1], "of": len(self.needs[0])} if self.needs else None,
        }


@dataclass
class ChecklistSection:
    id: str
    name: str
    spoiler: str | None
    items: list[ChecklistItem]


@dataclass
class Checklist:
    """An ordered list of things to complete, in sections: story missions by
    chapter, museum donations by type, bundles by room."""

    id: str
    name: str
    group: str
    sections: list[ChecklistSection]
    order: int = 100  # lists are shown by order, then id
    # A marker category this checklist owns: the category's pins are this checklist's items
    # (marker id = item id), shown as found when the item is done, and the sidebar lists the
    # checklist in the category's place. For pins that only approximate a list of steps.
    markers: str | None = None
    # Old ids of this checklist (or of checklists it was split from): saved progress on
    # check:<old>/<item id> moves to this checklist's item of the same id.
    previous_ids: list[str] = field(default_factory=list)
    # checklists/<id>.locations.json: where each item can be found, {item id: [[lat, lng], ...]},
    # on the mode's default map. Loaded on request; here, the items that have any.
    locations_file: Path | None = None
    located: list[str] = field(default_factory=list)

    def items(self) -> list[ChecklistItem]:
        return [i for s in self.sections for i in s.items]

    def to_api(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "group": self.group,
            "markers": self.markers,
            "located": self.located,
            "sections": [
                {"id": s.id, "name": s.name, "spoiler": s.spoiler, "items": [i.to_api() for i in s.items]}
                for s in self.sections
            ],
        }


@dataclass
class Mode:
    game: "Game"
    id: str
    name: str
    path: Path
    maps: list[str]  # ids of the game maps this mode uses, in display order
    categories: dict[str, Category]
    markers: dict[str, Marker]  # by key
    variant: dict[str, Any] | None = None
    previous_ids: list[str] = field(default_factory=list)
    # Ordered spoiler levels: {"label": "Chapter", "levels": [{"id", "name"}, ...]}
    spoilers: dict[str, Any] | None = None
    checklists: dict[str, Checklist] = field(default_factory=dict)

    @property
    def default_map(self) -> str | None:
        return self.maps[0] if self.maps else None

    def spoiler_ids(self) -> list[str]:
        return [lv["id"] for lv in self.spoilers["levels"]] if self.spoilers else []

    def checklist_items(self) -> dict[str, ChecklistItem]:
        return {i.key: i for c in self.checklists.values() for i in c.items()}

    def tracked_keys(self) -> set[str]:
        markers = {k for k, m in self.markers.items() if self.categories[m.category].tracked}
        return markers | set(self.checklist_items())

    def steam_items(self) -> dict[str, ChecklistItem]:
        """Checklist entries linked to a Steam achievement, by achievement API name."""
        return {i.steam: i for i in self.checklist_items().values() if i.steam}

    def save_format(self) -> str | None:
        """The save-file format of this game (game.yaml platforms.save.format), if it has one."""
        save = self.game.platforms.get("save")
        return str(save.get("format")) if isinstance(save, dict) and save.get("format") else None

    def save_items(self) -> dict[str, ChecklistItem | Marker]:
        """Checklist entries and markers linked to a save-file fact, by fact. Where an entry
        and a pin share a fact, the entry; save_links() has both."""
        linked: dict[str, ChecklistItem | Marker] = {m.save: m for m in self.markers.values() if m.save}
        linked.update((i.save, i) for i in self.checklist_items().values() if i.save)
        return linked

    def save_links(self) -> dict[str, list[ChecklistItem | Marker]]:
        """Everything a save-file fact ticks: an entry, a pin, or one of each."""
        linked: dict[str, list[ChecklistItem | Marker]] = {}
        for x in [*self.checklist_items().values(), *self.markers.values()]:
            if x.save:
                linked.setdefault(x.save, []).append(x)
        return linked

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name}

    def to_api(self) -> dict[str, Any]:
        game = self.game
        return {
            "game": {"id": game.id, "name": game.name, "platforms": game.platforms, "theme": game.theme},
            "id": self.id,
            "name": self.name,
            "sources": game.sources,
            "maps": [_map_api(game, game.maps[m]) for m in self.maps],
            "variant": self.variant,
            "categories": [asdict(c) for c in self.categories.values()],
            "markers": [m.to_api() for m in self.markers.values()],
            "spoilers": self.spoilers,
            "checklists": [c.to_api() for c in self.checklists.values()],
        }


@dataclass
class Game:
    id: str
    name: str
    path: Path
    platforms: dict[str, Any]
    sources: list[dict[str, Any]]
    maps: dict[str, MapDef]
    modes: dict[str, Mode] = field(default_factory=dict)
    # The game's look: THEME_KEYS -> "#rrggbb" (game.yaml theme:); empty keeps Cairn's own.
    theme: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "modes": [m.summary() for m in self.modes.values()],
            # For the game picker's tile art, which the browser loads from Steam's CDN.
            "steam_app_id": (self.platforms.get("steam") or {}).get("app_id"),
        }


def _map_api(game: Game, m: MapDef) -> dict[str, Any]:
    d = asdict(m)
    if not re.match(r"^https?://", m.url):
        d["url"] = f"/api/games/{game.id}/assets/{m.url}"
    d["styles"] = [{**s, "url": s["url"] if re.match(r"^https?://", s["url"]) else f"/api/games/{game.id}/assets/{s['url']}"}
                   for s in m.styles]
    return d


# A game's colours (game.yaml theme:); each becomes the UI's CSS variable of the same name.
THEME_KEYS = ("bg", "panel", "panel_2", "border", "text", "muted", "accent", "on_accent")


def _load_theme(raw: Any, problems: list[str]) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        problems.append("theme must be a mapping of colours")
        return {}
    theme = {}
    for key, value in raw.items():
        if key not in THEME_KEYS:
            problems.append(f"theme: unknown colour {key!r} (known: {', '.join(THEME_KEYS)})")
        elif not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            problems.append(f"theme.{key} must be a #rrggbb colour")
        else:
            theme[key] = value.lower()
    return theme


STYLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _load_style(raw: Any, where: str) -> tuple[dict[str, Any] | None, str | None]:
    """One map style: ({id, name, url, attribution, background, max_zoom, default}, None) or
    (None, problem). max_zoom is the deepest zoom that has tiles (Leaflet scales them up past
    it); default makes the style the one shown until a browser picks another."""
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not STYLE_ID_RE.match(raw["id"]):
        return None, f"{where}: a style needs an id (lower case letters, digits, - or _)"
    tiles = raw.get("tiles")
    if not isinstance(tiles, dict) or not isinstance(tiles.get("url"), str):
        return None, f"{where} style {raw['id']!r}: tiles.url is required"
    url = tiles["url"]
    if not re.match(r"^https?://", url) and (url.startswith("/") or ".." in Path(url).parts):
        return None, f"{where} style {raw['id']!r}: tiles.url must be http(s) or a path inside assets/"
    background = str(raw.get("background") or "")
    if background and not re.fullmatch(r"#[0-9a-fA-F]{3,8}", background):
        return None, f"{where} style {raw['id']!r}: background must be a #hex colour"
    native = tiles.get("max_zoom")
    if native is not None and (not isinstance(native, int) or isinstance(native, bool) or native < 0):
        return None, f"{where} style {raw['id']!r}: tiles.max_zoom must be a whole number, 0 or more"
    return {"id": raw["id"], "name": str(raw.get("name") or raw["id"]), "url": url,
            "attribution": str(tiles.get("attribution") or ""), "background": background,
            "max_zoom": native, "default": raw.get("default") is True}, None


LOCAL_STYLES_FILE = "map-styles.yaml"


def _add_local_styles(path: Path, maps: dict[str, "MapDef"]) -> None:
    """Map styles from the game's map-styles.yaml: a file only the server's own data
    volume has (pack upgrades never ship or replace it), for tiles that are fine to use
    at home but not to publish. Problems are logged and skipped, never fatal."""
    file = path / LOCAL_STYLES_FILE
    if not file.is_file():
        return
    try:
        raw = _read_yaml(file) or {}
    except yaml.YAMLError as e:
        log.warning("%s: not valid YAML, ignored: %s", file, e)
        return
    if not isinstance(raw, dict):
        log.warning("%s: must map a map id to a list of styles; ignored", file)
        return
    for map_id, styles in raw.items():
        m = maps.get(map_id)
        if m is None or not isinstance(styles, list):
            log.warning("%s: %r is not a map of this game (or has no style list); skipped", file, map_id)
            continue
        for s in styles:
            style, problem = _load_style(s, f"{file.name} map {map_id!r}")
            if problem:
                log.warning("%s", problem)
            elif style["id"] in {"default", *(x["id"] for x in m.styles)}:
                log.warning("%s: map %r already has a style %r; skipped", file, map_id, style["id"])
            else:
                if style["default"]:  # the server's own choice wins over the pack's
                    for other in m.styles:
                        other["default"] = False
                m.styles.append(style)


# ---------------------------------------------------------------- loading


def _read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_pos(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(_is_num(v) for v in value)


def _is_bounds(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(_is_pos(b) for b in value)


def _load_map(raw: Any, where: str, problems: list[str]) -> MapDef | None:
    if not isinstance(raw, dict):
        problems.append(f"{where}: must be a mapping")
        return None
    mid = raw.get("id")
    if not isinstance(mid, str) or not ID_RE.match(mid):
        problems.append(f"{where}: invalid id {mid!r}")
        return None
    where = f"map {mid!r}"
    name = str(raw.get("name") or mid)
    scale = raw.get("metres_per_unit")
    if scale is not None and not (_is_num(scale) and scale > 0):
        problems.append(f"{where}: metres_per_unit must be a positive number")
        return None
    tiles, image = raw.get("tiles"), raw.get("image")
    if (tiles is None) == (image is None):
        problems.append(f"{where}: needs exactly one of 'tiles' or 'image'")
        return None
    styles: list[dict[str, Any]] = []
    for s in raw.get("styles") or []:
        style, problem = _load_style(s, where)
        if problem:
            problems.append(problem)
        elif style["id"] == "default" or style["id"] in {x["id"] for x in styles}:
            problems.append(f"{where}: duplicate style id {style['id']!r}")
        elif style["default"] and any(x["default"] for x in styles):
            problems.append(f"{where}: only one style can be the default")
        else:
            styles.append(style)

    if tiles is not None:
        if not isinstance(tiles, dict) or not isinstance(tiles.get("url"), str):
            problems.append(f"{where}: tiles.url is required")
            return None
        for key in ("bounds",):
            if not _is_bounds(raw.get(key)):
                problems.append(f"{where}: {key} must be [[lat, lng], [lat, lng]]")
                return None
        if not _is_pos(raw.get("center")):
            problems.append(f"{where}: center must be [lat, lng]")
            return None
        tile_bounds = tiles.get("bounds")
        if tile_bounds is not None and not _is_bounds(tile_bounds):
            problems.append(f"{where}: tiles.bounds must be [[lat, lng], [lat, lng]]")
            return None
        return MapDef(
            id=mid,
            name=name,
            kind="tiles",
            url=tiles["url"],
            attribution=str(tiles.get("attribution") or ""),
            tile_bounds=tile_bounds,
            bounds=raw["bounds"],
            center=raw["center"],
            zoom=raw.get("zoom", 0),
            min_zoom=raw.get("min_zoom", 0),
            max_zoom=raw.get("max_zoom", 5),
            styles=styles,
            metres_per_unit=scale,
        )

    # Single image. Positions are pixels with the origin at the top-left:
    # pos = [-y, x], so the image spans [[-height, 0], [0, width]].
    if not isinstance(image, dict) or not isinstance(image.get("url"), str):
        problems.append(f"{where}: image.url is required")
        return None
    w, h = image.get("width"), image.get("height")
    if not (_is_num(w) and _is_num(h) and w > 0 and h > 0):
        problems.append(f"{where}: image.width and image.height must be positive numbers")
        return None
    url = image["url"]
    if not re.match(r"^https?://", url) and (url.startswith("/") or ".." in Path(url).parts):
        problems.append(f"{where}: image.url must be http(s) or a path inside assets/")
        return None
    return MapDef(
        id=mid,
        name=name,
        kind="image",
        url=url,
        attribution=str(image.get("attribution") or ""),
        bounds=[[-h, 0], [0, w]],
        center=raw.get("center") or [-h / 2, w / 2],
        zoom=raw.get("zoom", 0),
        min_zoom=raw.get("min_zoom", -3),
        max_zoom=raw.get("max_zoom", 3),
        styles=styles,
        metres_per_unit=scale,
    )


def _load_categories(raw_list: Any, problems: list[str]) -> dict[str, Category]:
    categories: dict[str, Category] = {}
    for i, raw in enumerate(raw_list or []):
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
        elif cat.icon is not None and not (isinstance(cat.icon, str) and ID_RE.match(cat.icon)):
            problems.append(f"category {cat.id!r}: icon must be an icon name such as 'chest'")
        elif cat.id in categories:
            problems.append(f"duplicate category id {cat.id!r}")
        else:
            categories[cat.id] = cat
    return categories


def _load_spoilers(raw: Any, errors: list[str]) -> dict[str, Any] | None:
    if raw is None:
        return None
    levels = raw.get("levels") if isinstance(raw, dict) else None
    if not isinstance(levels, list) or not levels:
        errors.append("spoilers.levels must be a non-empty list")
        return None
    out, seen = [], set()
    for i, lv in enumerate(levels):
        lid = lv.get("id") if isinstance(lv, dict) else None
        if not isinstance(lid, str) or not ID_RE.match(lid) or lid in seen:
            errors.append(f"spoilers.levels[{i}]: needs a unique id")
            continue
        seen.add(lid)
        out.append({"id": lid, "name": str(lv.get("name") or lid)})
    return {"label": str(raw.get("label") or "Spoiler level"), "levels": out}


def _load_checklist(path: Path, spoiler_ids: list[str], errors: list[str]) -> Checklist | None:
    where = f"checklists/{path.name}"
    list_id = path.stem
    if not ID_RE.match(list_id):
        errors.append(f"{where}: file name must be a valid id")
        return None
    raw = _read_yaml(path) or {}
    if not isinstance(raw, dict) or not isinstance(raw.get("sections"), list):
        errors.append(f"{where}: needs a 'sections' list")
        return None

    def spoiler_of(value: Any, fallback: str | None, at: str) -> str | None:
        if value is None:
            return fallback
        if value not in spoiler_ids:
            errors.append(f"{at}: unknown spoiler level {value!r}")
            return fallback
        return value

    sections, item_ids, section_ids = [], set(), set()
    for i, sec in enumerate(raw["sections"]):
        at = f"{where} sections[{i}]"
        if not isinstance(sec, dict) or not isinstance(sec.get("id"), str) or not ID_RE.match(sec["id"]):
            errors.append(f"{at}: needs a valid id")
            continue
        if sec["id"] in section_ids:
            errors.append(f"{at}: duplicate section id {sec['id']!r}")
            continue
        section_ids.add(sec["id"])
        sec_spoiler = spoiler_of(sec.get("spoiler"), None, at)
        items = []
        for j, it in enumerate(sec.get("items") or []):
            iat = f"{at}.items[{j}]"
            iid = it.get("id") if isinstance(it, dict) else None
            if not isinstance(iid, str) or not ID_RE.match(iid):
                errors.append(f"{iat}: invalid id {iid!r}")
                continue
            if iid in item_ids:
                errors.append(f"{iat}: duplicate id {iid!r} (item ids are unique per checklist)")
                continue
            item_ids.add(iid)
            items.append(ChecklistItem(
                id=iid,
                checklist=list_id,
                section=sec["id"],
                name=str(it.get("name") or iid),
                spoiler=spoiler_of(it.get("spoiler"), sec_spoiler, iat),
                notes=str(it.get("notes") or ""),
                links=[str(u) for u in it.get("links") or []],
                steam=str(it["steam"]) if it.get("steam") else None,
                save=str(it["save"]) if it.get("save") else None,
                implies=[str(k) for k in it.get("implies") or []],
                secret=bool(it.get("secret", False)),
                needs_raw=it.get("needs"),
            ))
        sections.append(ChecklistSection(sec["id"], str(sec.get("name") or sec["id"]), sec_spoiler, items))
    return Checklist(
        id=list_id, name=str(raw.get("name") or list_id), group=str(raw.get("group") or "Checklists"),
        sections=sections, order=int(raw.get("order", 100)),
        markers=str(raw["markers"]) if raw.get("markers") else None,
        previous_ids=_previous_ids(raw, list_id, errors),
    )


def _resolve_needs(mode: "Mode", item: ChecklistItem, tracked: set[str],
                   errors: list[str]) -> tuple[list[str], int] | None:
    """An entry's needs ({of, count}) as the item keys it counts and how many of them."""
    at = f"checklists/{item.checklist}: {item.id} needs"
    raw = item.needs_raw
    if not isinstance(raw, dict) or set(raw) - {"of", "count"} or "of" not in raw:
        errors.append(f"{at} must be a mapping with 'of' and an optional 'count'")
        return None
    of = raw["of"]
    if isinstance(of, list) and of and all(isinstance(k, str) for k in of):
        keys = list(dict.fromkeys(of))
        unknown = [k for k in keys if k not in tracked]
        if unknown:
            errors.append(f"{at} unknown item {unknown[0]!r}")
            return None
    elif isinstance(of, str) and of.startswith("checklist:") and of[10:] in mode.checklists:
        keys = [i.key for i in mode.checklists[of[10:]].items()]
    elif isinstance(of, str) and of.startswith("category:") and of[9:] in mode.categories \
            and mode.categories[of[9:]].tracked:
        keys = sorted(k for k, m in mode.markers.items() if m.category == of[9:])
    else:
        errors.append(f"{at}: 'of' must be checklist:<id>, category:<tracked category id> or a list of item keys")
        return None
    if item.key in keys:
        errors.append(f"{at} itself")
        return None
    count = raw.get("count", len(keys))
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(keys):
        errors.append(f"{at}: count must be a whole number from 1 to {len(keys)}")
        return None
    return keys, count


def _previous_ids(raw: dict, list_id: str, errors: list[str]) -> list[str]:
    prev = raw.get("previous_ids") or []
    if not isinstance(prev, list) or not all(isinstance(p, str) and ID_RE.match(p) for p in prev):
        errors.append(f"checklists/{list_id}: previous_ids must be a list of ids")
        return []
    return prev


def _load_locations(checklist: "Checklist", path: Path, errors: list[str]) -> None:
    """Checks checklists/<id>.locations.json and records which items it places."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        errors.append(f"checklists/{path.name}: {e}")
        return
    ids = {i.id for i in checklist.items()}
    if not isinstance(data, dict):
        errors.append(f"checklists/{path.name}: must map item ids to lists of [lat, lng]")
        return
    for item_id, points in data.items():
        if item_id not in ids:
            errors.append(f"checklists/{path.name}: unknown item {item_id!r}")
        elif not isinstance(points, list) or not all(_is_pos(p) for p in points):
            errors.append(f"checklists/{path.name}: {item_id}: points must be [lat, lng] pairs")
    checklist.locations_file = path
    checklist.located = sorted(k for k, v in data.items() if k in ids and v)


def _load_mode(game: Game, path: Path, problems: list[str]) -> Mode | None:
    prefix = f"{path.name}/"
    errors: list[str] = []
    meta = _read_yaml(path / "mode.yaml") or {}
    if not isinstance(meta, dict):
        problems.append(f"{prefix}mode.yaml must be a mapping")
        return None
    mode_id = meta.get("id")
    if mode_id != path.name or not ID_RE.match(str(mode_id)):
        errors.append(f"mode id {mode_id!r} must match its directory name {path.name!r}")

    map_ids = meta.get("maps")
    if map_ids is None:
        map_ids = list(game.maps)
    elif not isinstance(map_ids, list) or any(m not in game.maps for m in map_ids):
        errors.append(f"maps must list ids from game.yaml ({', '.join(game.maps) or 'none'})")
        map_ids = []

    variant = meta.get("variant")
    variant_values: set[str] | None = None
    if variant is not None:
        values = variant.get("values") if isinstance(variant, dict) else None
        if not isinstance(values, list) or not values:
            errors.append("variant.values must be a non-empty list")
            variant = None
        else:
            variant = {**variant, "values": [str(v) for v in values]}
            variant_values = set(variant["values"])

    previous = meta.get("previous_ids") or []
    if not isinstance(previous, list) or not all(isinstance(p, str) for p in previous):
        errors.append("previous_ids must be a list of strings")
        previous = []

    categories = _load_categories(meta.get("categories"), errors)
    spoilers = _load_spoilers(meta.get("spoilers"), errors)

    mode = Mode(
        game=game,
        id=str(mode_id),
        name=str(meta.get("name") or mode_id),
        path=path,
        maps=map_ids,
        categories=categories,
        markers={},
        variant=variant,
        previous_ids=previous,
        spoilers=spoilers,
    )

    checklist_dir = path / "checklists"
    loaded = []
    for cfile in sorted(checklist_dir.glob("*.yaml")) if checklist_dir.is_dir() else []:
        checklist = _load_checklist(cfile, mode.spoiler_ids(), errors)
        if checklist is not None:
            loaded.append(checklist)
    for checklist in sorted(loaded, key=lambda c: (c.order, c.id)):
        mode.checklists[checklist.id] = checklist
    if not categories and not mode.checklists:
        errors.append("mode declares no categories and has no checklists")

    # Cross-checks that need the whole mode loaded.
    tracked = mode.tracked_keys()
    steam_seen: dict[str, str] = {}
    # A save fact can tick one checklist entry and one map pin (the same thing, listed and on
    # the map, such as a treasure hunt rank and its pin), but not two of either.
    save_seen: dict[str, str] = {}
    for item in mode.checklist_items().values():
        if item.steam:
            if item.steam in steam_seen:
                errors.append(f"checklists/{item.checklist}: steam achievement {item.steam!r} "
                              f"is on both {steam_seen[item.steam]} and {item.key}")
            steam_seen[item.steam] = item.key
        if item.save:
            if item.save in save_seen:
                errors.append(f"checklists/{item.checklist}: save fact {item.save!r} "
                              f"is on both {save_seen[item.save]} and {item.key}")
            save_seen[item.save] = item.key

    markers_dir = path / "markers"
    for mfile in sorted(markers_dir.glob("*.yaml")) if markers_dir.is_dir() else []:
        cat_id = mfile.stem
        if cat_id not in categories:
            errors.append(f"markers/{mfile.name}: no category {cat_id!r} in mode.yaml")
            continue
        entries = _read_yaml(mfile) or []
        if not isinstance(entries, list):
            errors.append(f"markers/{mfile.name}: must be a list")
            continue
        if entries and not map_ids:
            errors.append(f"markers/{mfile.name}: this mode has no maps to place markers on")
            continue
        for j, raw in enumerate(entries):
            where = f"markers/{mfile.name}[{j}]"
            if not isinstance(raw, dict):
                errors.append(f"{where}: must be a mapping")
                continue
            mid = raw.get("id")
            if not isinstance(mid, str) or not ID_RE.match(mid):
                errors.append(f"{where}: invalid id {mid!r}")
                continue
            map_id = raw.get("map", mode.default_map)
            if map_id not in map_ids:
                errors.append(f"{where}: unknown map {map_id!r}")
                continue
            pos = raw.get("pos")
            if not _is_pos(pos):
                errors.append(f"{where}: pos must be [lat, lng]")
                continue
            if not game.maps[map_id].contains(*pos):
                errors.append(f"{where}: pos {pos} is outside map {map_id!r}")
                continue
            var = raw.get("variant")
            if var is not None:
                var = str(var)
                if variant_values is None or var not in variant_values:
                    errors.append(f"{where}: unknown variant {var!r}")
                    continue
            marker = Marker(
                id=mid,
                category=cat_id,
                map=map_id,
                name=str(raw.get("name") or mid),
                lat=float(pos[0]),
                lng=float(pos[1]),
                notes=str(raw.get("notes") or ""),
                links=[str(u) for u in raw.get("links") or []],
                variant=var,
                save=str(raw["save"]) if raw.get("save") else None,
                item=str(raw["item"]) if raw.get("item") else None,
            )
            if marker.key in mode.markers:
                errors.append(f"{where}: duplicate id {mid!r}")
                continue
            mode.markers[marker.key] = marker

    # implies and needs can name markers too, so they are checked once those are loaded.
    tracked = mode.tracked_keys()
    for item in mode.checklist_items().values():
        if item.needs_raw is not None:
            item.needs = _resolve_needs(mode, item, tracked, errors)
    for item in mode.checklist_items().values():
        if item.needs and any(mode.checklist_items()[k].needs for k in item.needs[0] if k in mode.checklist_items()):
            errors.append(f"checklists/{item.checklist}: {item.id} needs an entry that has needs itself")
            item.needs = None
    for item in mode.checklist_items().values():
        for key in item.implies:
            if key not in tracked or key == item.key:
                errors.append(f"checklists/{item.checklist}: {item.id} implies unknown item {key!r}")

    for checklist in mode.checklists.values():
        loc = path / "checklists" / f"{checklist.id}.locations.json"
        if loc.is_file():
            if not mode.default_map:
                errors.append(f"checklists/{loc.name}: this mode has no maps to place them on")
            else:
                _load_locations(checklist, loc, errors)
    taken = set(mode.checklists)
    for checklist in mode.checklists.values():
        for old in checklist.previous_ids:
            if old in taken:
                errors.append(f"checklists/{checklist.id}: previous id {old!r} is a checklist of this mode")

    for checklist in mode.checklists.values():
        if checklist.markers is None:
            continue
        cat = mode.categories.get(checklist.markers)
        if cat is None:
            errors.append(f"checklists/{checklist.id}: markers: unknown category {checklist.markers!r}")
        elif cat.tracked:
            errors.append(f"checklists/{checklist.id}: markers: category {checklist.markers!r} must have "
                          "tracked: false (the checklist does the counting)")
    owners = {c.markers: c for c in mode.checklists.values() if c.markers}
    entries = mode.checklist_items()
    for marker in mode.markers.values():
        if marker.item is None:
            continue
        owner = owners.get(marker.category)
        if owner is None:
            errors.append(f"markers/{marker.category}: {marker.id} has item: but no checklist owns the category")
        elif f"check:{owner.id}/{marker.item}" not in entries:
            errors.append(f"markers/{marker.category}: {marker.id}: item {marker.item!r} is not an entry of "
                          f"checklist {owner.id!r}")
    pin_seen: dict[str, str] = {}
    for marker in mode.markers.values():
        if marker.save:
            if marker.save in pin_seen:
                errors.append(f"markers/{marker.category}: save fact {marker.save!r} "
                              f"is on both {pin_seen[marker.save]} and {marker.key}")
            pin_seen[marker.save] = marker.key
    if (save_seen or pin_seen) and mode.save_format() is None:
        # Not fatal: a data volume can keep the player's own game.yaml while an update
        # brings save: links. Save import is just off until it's added.
        log.warning("%s/%s: entries have save: but game.yaml has no platforms.save.format;"
                    " save import is off for this mode", game.id, mode.id)

    problems.extend(prefix + e for e in errors)
    return mode


def load_game(path: Path) -> Game:
    """Load and validate one game pack. Raises PackError listing every problem."""
    problems: list[str] = []
    game_file = path / "game.yaml"
    if not game_file.is_file():
        raise PackError(path, ["missing game.yaml"])
    meta = _read_yaml(game_file) or {}
    if not isinstance(meta, dict):
        raise PackError(path, ["game.yaml must be a mapping"])

    fmt = meta.get("format")
    if fmt != FORMAT_VERSION:
        raise PackError(
            path, [f"game.yaml format {fmt!r} is not supported (this Cairn reads format {FORMAT_VERSION})"]
        )
    game_id = meta.get("id")
    if not isinstance(game_id, str) or not ID_RE.match(game_id):
        problems.append(f"invalid game id {game_id!r}")
    elif game_id != path.name:
        problems.append(f"game id {game_id!r} does not match directory name {path.name!r}")
    if not isinstance(meta.get("name"), str):
        problems.append("missing 'name'")

    maps: dict[str, MapDef] = {}
    for i, raw in enumerate(meta.get("maps") or []):
        m = _load_map(raw, f"maps[{i}]", problems)
        if m is None:
            continue
        if m.id in maps:
            problems.append(f"duplicate map id {m.id!r}")
        else:
            maps[m.id] = m
    _add_local_styles(path, maps)

    game = Game(
        id=str(game_id),
        name=str(meta.get("name")),
        path=path,
        platforms=meta.get("platforms") or {},
        sources=meta.get("sources") or [],
        maps=maps,
        theme=_load_theme(meta.get("theme"), problems),
    )

    for mode_dir in sorted(p for p in path.iterdir() if (p / "mode.yaml").is_file()):
        mode = _load_mode(game, mode_dir, problems)
        if mode is not None:
            game.modes[mode.id] = mode
    if not game.modes:
        problems.append("game has no modes (a <mode>/mode.yaml directory)")

    seen: dict[str, str] = {}
    for mode in game.modes.values():
        for old in mode.previous_ids:
            if old in game.modes or old in seen:
                problems.append(f"previous id {old!r} of mode {mode.id!r} is already in use")
            seen[old] = mode.id

    if problems:
        raise PackError(path, problems)
    return game


# ---------------------------------------------------------------- install and upgrade


def is_legacy_pack(path: Path) -> bool:
    """A pack from before format 1: pack.yaml at the top, no game.yaml."""
    return (path / "pack.yaml").is_file() and not (path / "game.yaml").exists()


LEGACY_DIR = ".legacy"


def set_aside_legacy_packs(root: Path) -> list[Path]:
    """Move pre-format-1 packs to <root>/.legacy/ so they can be merged after loading."""
    moved = []
    if not root.is_dir():
        return moved
    for d in sorted(p for p in root.iterdir() if p.is_dir() and is_legacy_pack(p)):
        dest = root / LEGACY_DIR / d.name
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            dest = dest.with_name(f"{d.name}-{len(list(dest.parent.iterdir()))}")
        d.rename(dest)
        log.warning("Moved old-format pack %s to %s", d, dest)
        moved.append(dest)
    return moved


BUNDLE_MANIFEST = ".cairn-bundle.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_marker_file(rel: Path) -> bool:
    return len(rel.parts) == 3 and rel.parts[1] == "markers" and rel.suffix == ".yaml"


def _marker_ids(path: Path) -> list[str]:
    try:
        data = _read_yaml(path) or []
    except yaml.YAMLError:
        return []
    return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]


def seed_packs(target: Path, seed: Path) -> dict[str, list[str]]:
    """Install and update the game packs bundled with this build into `target`.

    The Docker image ships packs in a read-only location; the data volume holds
    the live copy, which edit mode writes to. On every start:

    - a game not in the volume is copied in whole;
    - a new bundled file is copied in;
    - other files (game.yaml, mode.yaml, checklists, assets) are replaced with the
      bundled version, unless the user changed them since the last install, in
      which case the user's file is kept;
    - a marker file the user has not changed since the last install is replaced
      with the bundled version; one they changed (markers placed, edited or
      deleted in the app) is merged: the user's markers are kept as they are,
      and markers the bundle has added since the last install are appended. A
      bundled marker the user deleted is not brought back. Save links (save:)
      and entry links (item:) on the user's copies of bundled markers follow
      the bundle, because they belong to the pack and the app never edits them.

    What was installed is recorded in <target>/.cairn-bundle.json. Volumes
    from before that record existed are treated as unchanged by the user,
    except that a replaced file is first saved as <name>.bak.

    - a file an earlier bundle installed that this one no longer ships is removed,
      unless the user changed it, in which case it is kept.

    Returns {"installed": [...], "updated": [...], "kept": [...], "removed": [...]} as paths.
    """
    report: dict[str, list[str]] = {"installed": [], "updated": [], "kept": [], "removed": []}
    target.mkdir(parents=True, exist_ok=True)
    if not seed.is_dir() or seed.resolve() == target.resolve():
        return report

    manifest_path = target / BUNDLE_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    files: dict[str, str] = manifest.get("files", {})
    marker_ids: dict[str, list[str]] = manifest.get("markers", {})
    new_files: dict[str, str] = {}
    new_marker_ids: dict[str, list[str]] = {}

    for game_dir in sorted(p for p in seed.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if not (target / game_dir.name).exists():
            shutil.copytree(game_dir, target / game_dir.name)
            report["installed"].append(game_dir.name)
        for src in sorted(p for p in game_dir.rglob("*") if p.is_file()):
            rel = src.relative_to(game_dir)
            key = f"{game_dir.name}/{rel.as_posix()}"
            dest = target / key
            new_files[key] = _sha256(src)
            if _is_marker_file(rel):
                new_marker_ids[key] = _marker_ids(src)
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                if game_dir.name not in report["installed"]:
                    report["installed"].append(key)
                continue
            if _sha256(dest) == new_files[key]:
                continue

            if _is_marker_file(rel) and key in files and _sha256(dest) == files[key]:
                # Not edited since we installed it: take the bundled file whole,
                # so changes to existing markers (names, notes) arrive too.
                shutil.copy2(src, dest)
                report["updated"].append(key)
                continue
            if _is_marker_file(rel):
                previously = set(marker_ids[key]) if key in marker_ids else None
                have = set(_marker_ids(dest))
                bundled = _read_yaml(src) or []
                added = [
                    m for m in bundled
                    if isinstance(m, dict) and m.get("id") not in have
                    and (previously is None or m.get("id") not in previously)
                ]
                current = _read_yaml(dest) or []
                relinked = _relink_bundle_fields(current, bundled)
                if added or relinked:
                    dest.write_text(
                        MARKER_FILE_HEADER
                        + yaml.safe_dump(current + added, sort_keys=False, allow_unicode=True, width=100,
                                         default_flow_style=None),
                        encoding="utf-8",
                    )
                    what = [f"+{len(added)} markers"] if added else []
                    what += [f"{relinked} save or item links"] if relinked else []
                    report["updated"].append(f"{key} ({', '.join(what)})")
                continue

            if key in files and _sha256(dest) != files[key]:
                # Changed by the user since we installed it: theirs wins.
                report["kept"].append(key)
                new_files[key] = files[key]
                continue
            if key not in files:
                shutil.copy2(dest, dest.with_name(dest.name + ".bak"))
            shutil.copy2(src, dest)
            report["updated"].append(key)

    # Files an earlier bundle installed that this one no longer has (a checklist split
    # into several, say): removed if the user hasn't changed them, else kept.
    bundled_games = {p.name for p in seed.iterdir() if p.is_dir() and not p.name.startswith(".")}
    for key, digest in files.items():
        if key in new_files or key.split("/", 1)[0] not in bundled_games:
            continue
        dest = target / key
        if not dest.is_file():
            continue
        if _sha256(dest) == digest:
            dest.unlink()
            report["removed"].append(key)
        else:
            report["kept"].append(f"{key} (no longer bundled; yours, so kept)")

    manifest_path.write_text(
        json.dumps({"files": new_files, "markers": new_marker_ids}, indent=1, sort_keys=True), encoding="utf-8"
    )
    for kind, paths in report.items():
        if paths:
            log.warning("Bundled packs %s: %s", kind, ", ".join(paths))
    return report


def _relink_bundle_fields(current: list, bundled: list) -> int:
    """Give the user's copies of bundled markers the bundle's save: and item: links. Returns how
    many markers changed."""
    bundle = {m["id"]: m for m in bundled if isinstance(m, dict) and "id" in m}
    changed = 0
    for m in current:
        if not isinstance(m, dict) or m.get("id") not in bundle:
            continue
        before = dict(m)
        for field_name in ("save", "item"):
            if bundle[m["id"]].get(field_name):
                m[field_name] = bundle[m["id"]][field_name]
            else:
                m.pop(field_name, None)
        changed += m != before
    return changed


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "marker"


class PackStore:
    """All game packs under a directory, plus marker editing that writes back to YAML."""

    def __init__(self, root: Path):
        self.root = root
        self._lock = threading.Lock()
        self.games: dict[str, Game] = {}
        self.reload()

    def reload(self) -> None:
        games = {}
        if self.root.is_dir():
            for d in sorted(self.root.iterdir()):
                if not d.is_dir() or d.name.startswith("."):
                    continue
                if not (d / "game.yaml").is_file():
                    log.warning("Ignoring %s: no game.yaml", d)
                    continue
                game = load_game(d)
                games[game.id] = game
        self.games = games

    def get_mode(self, game_id: str, mode_id: str) -> Mode | None:
        game = self.games.get(game_id)
        return game.modes.get(mode_id) if game else None

    def moved_items(self) -> list[tuple[Mode, dict[str, str]]]:
        """Per mode, saved keys a checklist's previous_ids moved: {old key: new key}."""
        out = []
        for game in self.games.values():
            for mode in game.modes.values():
                moves = {f"check:{old}/{item.id}": item.key
                         for checklist in mode.checklists.values() for old in checklist.previous_ids
                         for item in checklist.items()}
                if moves:
                    out.append((mode, moves))
        return out

    def resolve_previous_id(self, old_id: str) -> Mode | None:
        """The mode that used to be called `old_id` (a pre-format-1 pack id, or a renamed mode)."""
        for game in self.games.values():
            for mode in game.modes.values():
                if old_id in mode.previous_ids:
                    return mode
        return None

    def merge_legacy_markers(self, legacy_dirs: list[Path]) -> int:
        """Add markers from set-aside old packs that the new packs lack (e.g. ones
        placed in the app). Returns how many were added. Each legacy dir is
        renamed with a .merged suffix afterwards so it is only merged once."""
        added = 0
        for d in legacy_dirs:
            meta = _read_yaml(d / "pack.yaml") or {}
            mode = self.resolve_previous_id(str(meta.get("id")))
            if mode is None or mode.default_map is None:
                log.warning("Old pack %s has no matching mode; left as is", d)
                continue
            changed: set[str] = set()
            merged = 0
            for mfile in sorted((d / "markers").glob("*.yaml")):
                if mfile.stem not in mode.categories:
                    continue
                for raw in _read_yaml(mfile) or []:
                    try:
                        marker = Marker(
                            id=raw["id"],
                            category=mfile.stem,
                            map=mode.default_map,
                            name=str(raw.get("name") or raw["id"]),
                            lat=float(raw["pos"][0]),
                            lng=float(raw["pos"][1]),
                            notes=str(raw.get("notes") or ""),
                            links=[str(u) for u in raw.get("links") or []],
                            variant=None if raw.get("variant") is None else str(raw["variant"]),
                        )
                    except (KeyError, TypeError, ValueError, IndexError):
                        continue
                    if marker.key not in mode.markers:
                        mode.markers[marker.key] = marker
                        changed.add(marker.category)
                        merged += 1
            for cat in changed:
                self._write_category(mode, cat)
            d.rename(d.with_name(d.name + ".merged"))
            log.warning("Merged %d markers from old pack %s into %s/%s", merged, d, mode.game.id, mode.id)
            added += merged
        return added

    def _write_category(self, mode: Mode, category: str) -> None:
        markers = [
            m.to_yaml(mode.default_map) for m in mode.markers.values() if m.category == category
        ]
        out = mode.path / "markers" / f"{category}.yaml"
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(".yaml.tmp")
        tmp.write_text(
            MARKER_FILE_HEADER
            + yaml.safe_dump(markers, sort_keys=False, allow_unicode=True, width=100, default_flow_style=None),
            encoding="utf-8",
        )
        tmp.replace(out)

    def _check(self, mode: Mode, category: str, map_id: str | None, lat: float, lng: float, variant: str | None) -> str:
        map_id = map_id or mode.default_map
        if map_id is None:
            raise ValueError("this mode has no maps")
        if category not in mode.categories:
            raise KeyError(f"unknown category {category!r}")
        if map_id not in mode.maps:
            raise ValueError(f"unknown map {map_id!r}")
        if variant is not None and (not mode.variant or variant not in mode.variant["values"]):
            raise ValueError(f"unknown variant {variant!r}")
        if not mode.game.maps[map_id].contains(lat, lng):
            raise ValueError("position is outside the map bounds")
        return map_id

    def add_marker(
        self,
        mode: Mode,
        *,
        category: str,
        name: str,
        lat: float,
        lng: float,
        map: str | None = None,
        notes: str = "",
        links: list[str] | None = None,
        variant: str | None = None,
    ) -> Marker:
        with self._lock:
            map_id = self._check(mode, category, map, lat, lng, variant)
            base = slugify(name)
            mid, n = base, 2
            while f"marker:{category}/{mid}" in mode.markers:
                mid, n = f"{base}-{n}", n + 1
            marker = Marker(mid, category, map_id, name, lat, lng, notes, links or [], variant)
            mode.markers[marker.key] = marker
            self._write_category(mode, category)
            return marker

    def update_marker(self, mode: Mode, key: str, **changes: Any) -> Marker:
        with self._lock:
            marker = mode.markers.get(key)
            if marker is None:
                raise LookupError(key)
            map_id = changes.get("map") or marker.map
            lat = changes["lat"] if changes.get("lat") is not None else marker.lat
            lng = changes["lng"] if changes.get("lng") is not None else marker.lng
            variant = changes.get("variant", marker.variant)
            self._check(mode, marker.category, map_id, lat, lng, variant)
            for name in ("map", "name", "lat", "lng", "notes", "links"):
                if changes.get(name) is not None:
                    setattr(marker, name, changes[name])
            if "variant" in changes:
                marker.variant = changes["variant"]
            self._write_category(mode, marker.category)
            return marker

    def delete_marker(self, mode: Mode, key: str) -> None:
        with self._lock:
            marker = mode.markers.pop(key, None)
            if marker is None:
                raise LookupError(key)
            self._write_category(mode, marker.category)
