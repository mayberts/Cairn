"""Build a local-only Red Dead Redemption pack with jeanropke's RDRMap markers.

Usage:
    uv run python tools/import_jeanropke_rdr1.py PACKS_DIR [--tiles-zoom 12] [--retile] [--cache DIR]
        [--base packs/rdr1]

Writes a complete `rdr1` game pack to PACKS_DIR/rdr1: the bundled pack (--base) plus
a map per mode, marker categories and markers from https://jeanropke.github.io/RDRMap/.
PACKS_DIR can be the `packs` folder of your Cairn data volume, or any folder
whose `rdr1` you then copy over `packs/rdr1` there. Restart Cairn afterwards.
Saved progress is kept in the database, so replacing the folder loses nothing.

**Personal use only.** RDRMap's data and tiles carry no licence. They are used
here with the author's informal permission, for one person's own server, so
this output must not be committed, published or baked into an image. See
docs/research/rdr1-map-sources.md.

--tiles-zoom Z downloads the map tiles at zoom Z (8-13; 12 gives a 3576x2682
image, 13 the full 7152x5364) once and stitches them into
assets/maps/rdr1-{base,undead}.jpg, so the server never loads them from the
CDN. That step needs Pillow: `uv run --with pillow python tools/...` (the Docker image
doesn't have it). Images already there are kept, so a re-run doesn't download them again;
--retile downloads them anyway. --tiles-zoom 0 skips tiles; then put your own images of
the same area at those paths.

--cache DIR keeps the downloaded data files (and reads them from there if
present), so a re-run works offline.

Markers also get save links (save:), so uploading a save ticks them: treasure hunts,
gang hideouts, bounties and outfit scraps, and in Undead Nightmare cemeteries, towns,
treasure and outfit scraps. Which save record means which marker comes from RDRMap's
own save import, read at run time like its other data.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

import yaml

SITE = "https://jeanropke.github.io/RDRMap/"
TILES = "https://map-tiles.b-cdn.net/assets/rdr2/{mode}/{z}/{x}_{y}.png?v=2"
# RDRMap's coordinate space (assets/index-*.js): image pixels on a
# 7152x5364 base image; tiles are 256 px, zoom 13 is native, and tile
# (4064, 4064) at zoom 13 holds pixel (0, 0). One pixel is one game metre: distances between
# ten towns' markers match their world positions (docs/research/rdr1-map-sources.md).
METRES_PER_PIXEL = 1.0
WIDTH, HEIGHT, TILE, NATIVE_ZOOM, ORIGIN = 7152, 5364, 256, 13, 4064
MODES = {"base": "story", "undead": "undead-nightmare"}
MAPS = {"base": ("world", "Western Border States"), "undead": ("undead", "Undead Nightmare")}
ATTRIBUTION = 'Map and markers: <a href="https://jeanropke.github.io/RDRMap/">jeanropke RDRMap</a> (personal use)'

COLOURS = {
    "dark_red": "#a83232", "red": "#e04848", "purple": "#9b59b6", "plum": "#c58fd0",
    "steel_blue": "#5d8fb8", "blue": "#4a7fe0", "cyan": "#3cc2d0", "green": "#6aa84f",
    "gold": "#e0b050", "orange": "#e08a3c",
}

# dataset id -> (category id, name, group, tracked, shown, icon). The icon is a name from
# web/icons.js, for the pins shown when zoomed in. Dataset ids without
# a mode prefix are the base game; "undead_" ones are Undead Nightmare.
# A None category id splits the dataset into one category per RDRMap category.
CATEGORIES: dict[str, tuple[str | None, str, str, bool, bool, str]] = {
    "treasures": ("treasures", "Treasure hunts", "Collectibles", True, True, "map"),
    "gang_hideouts": ("gang_hideouts", "Gang hideouts", "Collectibles", True, True, "tent"),
    "bounty_targets": ("bounties", "Bounty targets", "Collectibles", True, True, "star"),
    "outfits": ("outfit_scraps", "Outfit scraps", "Collectibles", True, True, "hanger"),
    "weapons": ("weapons", "Weapon pickups", "Collectibles", True, True, "revolver"),
    "chests": ("chests", "Chests", "Collectibles", True, False, "chest"),
    "supply_boxes": ("supply_boxes", "Supply boxes", "Collectibles", True, False, "box"),
    "plants": (None, "", "Plants", False, False, "flower"),
    "story_missions": ("mission_starts", "Story mission starts", "Missions", False, False, "flag"),  # names are spoilers
    "stranger_missions": ("strangers", "Strangers", "Missions", False, True, "question"),
    "activities": ("jobs", "Jobs and wanted posters", "Activities", False, False, "envelope"),
    "random_encounters": ("encounters", "Random encounters", "Activities", False, False, "person"),
    "entertainment": ("minigames", "Minigames", "Activities", False, False, "card"),
    "safehouses": ("safehouses", "Safehouses", "Places", False, True, "house"),
    "saloons": ("saloons", "Saloons", "Places", False, False, "bottle"),
    "services": ("shops", "Shops and doctors", "Places", False, False, "bag"),
    "telegraph_offices": ("telegraph", "Telegraph offices", "Places", False, False, "envelope"),
    "train_stations": ("trains", "Train stations", "Places", False, False, "train"),
    "stagecoaches": ("stagecoaches", "Stagecoach stops", "Places", False, False, "horseshoe"),
    "newspaper_vendors": ("newspapers", "Newspaper vendors", "Places", False, False, "paper"),
    "undead_treasures": ("treasures", "Treasure hunts", "Collectibles", True, True, "map"),
    "undead_cemeteries": ("cemeteries", "Cemeteries", "Collectibles", True, True, "grave"),
    "undead_town_defense": ("town_defense", "Town defense", "Collectibles", True, True, "shield"),
    "undead_missing_person_rescues": ("rescues", "Missing person rescues", "Collectibles", True, True, "person"),
    "undead_outfits": ("outfit_scraps", "Outfit scraps", "Collectibles", True, True, "hanger"),
    "undead_weapons": ("weapons", "Weapon pickups", "Collectibles", True, True, "revolver"),
    "undead_supply_boxes": ("supply_boxes", "Supply boxes", "Collectibles", True, False, "box"),
    "undead_story_missions": ("mission_starts", "Story mission starts", "Missions", False, False, "flag"),
    "undead_stranger_missions": ("strangers", "Strangers", "Missions", False, True, "question"),
    "undead_activities": ("missing_persons", "Missing persons", "Activities", False, False, "person"),
    "undead_random_encounters": ("encounters", "Random encounters", "Activities", False, False, "person"),
}


# RDRMap has no text for these; the notes say what its own data and checklist labels
# say ("Story missions", "Stranger missions", "Survivor missions", "Cemeteries cleared",
# "Towns saved"), and who gives each mission (its category name). No story details.
FALLBACK_NOTES = {
    "mission_starts": {"base": "Story mission start. Given by {giver}.", "undead": "Story mission start. Given by {giver}."},
    "strangers": {"base": "Stranger mission for {giver}.", "undead": "Survivor mission for {giver}."},
    "cemeteries": {"undead": "Cemetery to clear of the undead."},
    "town_defense": {"undead": "Town to save from the undead."},
}


def ident(key: str) -> str:
    out = re.sub(r"[^a-z0-9_-]+", "-", key.lower()).strip("-_")
    return out if re.match(r"^[a-z0-9]", out) else f"m{out}"


def fetch(path: str, cache: Path | None) -> bytes:
    local = cache / path if cache else None
    if local and local.is_file():
        return local.read_bytes()
    with urllib.request.urlopen(SITE + path, timeout=60) as r:  # noqa: S310 (fixed https URL)
        data = r.read()
    if local:
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
    return data


def save_table(cache: Path | None) -> dict[str, dict[str, dict]]:
    """RDRMap's own table of which save record marks each of its markers done ({mode: {key: rule}}),
    read from the site's save-import script, so it stays with RDRMap's data (personal use, like
    the markers). Empty, with a warning, if the site's layout has changed."""
    try:
        page = fetch("index.html", cache).decode("utf-8", "replace")
        bundle_path = re.search(r"assets/index-[A-Za-z0-9_-]+\.js", page).group(0)
        bundle = fetch(bundle_path, cache).decode("utf-8", "replace")
        service = re.search(r"RdrSaveImportService-[A-Za-z0-9_-]+\.js", bundle).group(0)
        script = fetch(f"assets/{service}", cache).decode("utf-8", "replace")
        table = json.loads(re.search(r'JSON\.parse\(`(\{"base":\s*\{"entries".*?)`\)', script, re.S).group(1))
        return {mode: {e["key"]: e for e in table[mode]["entries"]} for mode in table}
    except (AttributeError, KeyError, ValueError, OSError) as e:
        print(f"  no save links: could not read RDRMap's save table ({e})")
        return {}


def save_fact(rule: dict | None, mode: str) -> str | None:
    """Cairn's save fact (cairn/saves.py, format rdr1) for one rule of RDRMap's table, or None.
    Count-based rules (missing person rescues) don't say which marker, so they are left out."""
    if not rule:
        return None
    u = "undead-" if mode == "undead" else ""
    if rule["kind"] == "bit":
        return f"bit:{rule['groupIndex']}:{rule['bit']}"
    if rule["kind"] == "treasure":
        return f"{u}treasure:{rule['rank']}"
    if rule["kind"] == "outfit_scrap" and len(rule.get("outfitIds", [])) == 1 and rule["mask"] & (rule["mask"] - 1) == 0:
        return f"scrap:{rule['outfitIds'][0]}:{rule['mask'].bit_length() - 1}"
    return None


def build_markers(cache: Path | None) -> dict[str, dict[str, dict]]:
    """{cairn mode: {category id: {"category": {...}, "markers": [...]}}}"""
    index = json.loads(fetch("data/datasets.json", cache))["datasets"]
    names = json.loads(fetch("locales/en.json", cache))
    out: dict[str, dict[str, dict]] = {m: {} for m in MODES.values()}
    rules = save_table(cache)
    linked = 0
    used: dict[str, set[str]] = {m: set() for m in MODES}  # a save fact may link only one marker per mode
    unknown = []
    for ds in index:
        if ds["id"] not in CATEGORIES:
            unknown.append(ds["id"])
            continue
        cat_id, cat_name, group, tracked, shown, icon = CATEGORIES[ds["id"]]
        ds_mode = ds.get("mode", "base")
        for rcat in json.loads(fetch(ds["path"], cache)):
            for m in rcat["markers"]:
                for mode in m.get("modes") or rcat.get("modes") or [ds_mode]:
                    if mode not in MODES or (ds_mode != "base" and mode != ds_mode):
                        continue
                    cid = cat_id or ident(rcat["key"])
                    cname = cat_name or names.get(f"base.{rcat['key']}.name") or rcat["key"]
                    bucket = out[MODES[mode]].setdefault(cid, {
                        "category": {"id": cid, "name": cname, "group": group, "icon": icon,
                                     "colour": COLOURS.get(rcat.get("marker_color"), "#888888"),
                                     "tracked": tracked, **({} if shown else {"shown": False})},
                        "markers": [], "ids": set(),
                    })
                    lookup = [f"{p}.{k}" for p in (mode, "base") for k in (m["key"], m.get("i18nKey"), rcat["key"]) if k]
                    name = next((names[f"{k}.name"] for k in lookup if f"{k}.name" in names), m["key"])
                    # Undead Nightmare reuses base-game items (plants) whose text is only under "base.".
                    desc = next((names[f"{k}.desc"] for k in lookup if names.get(f"{k}.desc")), "")
                    if not desc and cid in FALLBACK_NOTES:
                        giver = names.get(f"{mode}.{rcat['key']}.name") or names.get(f"base.{rcat['key']}.name", "")
                        desc = FALLBACK_NOTES[cid][mode].format(giver=giver)
                    mid = ident(m["key"])
                    n = 2
                    while mid in bucket["ids"]:
                        mid, n = f"{ident(m['key'])}-{n}", n + 1
                    bucket["ids"].add(mid)
                    marker = {"id": mid, "name": name, "pos": [round(-m["y"], 2), round(m["x"], 2)]}
                    if desc:
                        marker["notes"] = desc
                    # The table names Undead Nightmare markers with an "undead_" prefix.
                    rule_key = m["key"] if mode == "base" else f"undead_{m['key']}"
                    fact = save_fact(rules.get(mode, {}).get(rule_key), mode) if tracked else None
                    if fact and fact not in used[mode]:
                        used[mode].add(fact)
                        marker["save"] = fact
                        linked += 1
                    bucket["markers"].append(marker)
    if unknown:
        print(f"  skipped datasets with no category mapping: {', '.join(unknown)}")
    print(f"  save links (from RDRMap's save table): {linked} markers")
    return out


def stitch(mode: str, zoom: int, dest: Path) -> None:
    from PIL import Image  # only needed for tiles

    scale = 2 ** (NATIVE_ZOOM - zoom)
    w, h = -(-WIDTH // scale), -(-HEIGHT // scale)
    origin = ORIGIN // scale
    cols, rows = -(-w // TILE), -(-h // TILE)
    canvas = Image.new("RGB", (cols * TILE, rows * TILE), (24, 22, 20))
    missing = 0
    for ty in range(rows):
        for tx in range(cols):
            url = TILES.format(mode=mode, z=zoom, x=origin + tx, y=origin + ty)
            try:
                with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310
                    tile = Image.open(io.BytesIO(r.read())).convert("RGBA")
                canvas.paste(tile, (tx * TILE, ty * TILE), tile)
            except Exception:  # noqa: BLE001 - edge tiles may not exist
                missing += 1
        print(f"\r  {mode} tiles: row {ty + 1}/{rows}", end="", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.crop((0, 0, w, h)).save(dest, quality=88)
    print(f"\r  {dest}: {w}x{h} from {cols * rows - missing}/{cols * rows} tiles")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packs_dir", type=Path)
    # The bundled pack: in the Docker image it's under CAIRN_SEED_PACKS_DIR (/app/packs-default).
    bundled = Path(os.environ.get("CAIRN_SEED_PACKS_DIR") or Path(__file__).resolve().parent.parent / "packs")
    ap.add_argument("--base", type=Path, default=bundled / "rdr1")
    ap.add_argument("--tiles-zoom", type=int, default=12, help="8-13, or 0 to skip tiles")
    ap.add_argument("--retile", action="store_true", help="download the tiles even if the map images exist")
    ap.add_argument("--cache", type=Path)
    args = ap.parse_args()
    if args.tiles_zoom and not 8 <= args.tiles_zoom <= NATIVE_ZOOM:
        sys.exit("--tiles-zoom must be 8-13, or 0")
    args.out = args.packs_dir / "rdr1"
    if args.out.resolve() == args.base.resolve():
        sys.exit("PACKS_DIR must not be the repo's packs/: this output is for your data volume only")
    images = {m: args.out / "assets" / "maps" / f"rdr1-{m}.jpg" for m in MAPS}
    tiles = [m for m, img in images.items() if args.tiles_zoom and (args.retile or not img.is_file())]
    if tiles:
        try:  # checked before anything is written, so a missing Pillow changes nothing
            import PIL  # noqa: F401
        except ImportError:
            sys.exit("Making the map images needs Pillow, which isn't installed here (the Docker image doesn't "
                     "have it). Run with `uv run --with pillow`, or pass --tiles-zoom 0 to skip the images.")

    data = build_markers(args.cache)
    if args.out.exists():
        keep_assets = args.out / "assets"
        tmp = args.out.with_name(args.out.name + ".assets-tmp")
        if keep_assets.is_dir():
            shutil.move(keep_assets, tmp)
        shutil.rmtree(args.out)
    shutil.copytree(args.base, args.out)
    if (tmp := args.out.with_name(args.out.name + ".assets-tmp")).is_dir():
        shutil.move(tmp, args.out / "assets")

    game_file = args.out / "game.yaml"
    game = yaml.safe_load(game_file.read_text(encoding="utf-8"))
    game["sources"] = [*(game.get("sources") or []),
                       {"name": "jeanropke RDRMap (markers and map; personal use, no licence)", "url": SITE,
                        "licence": "none; used with the author's permission"}]
    game["maps"] = [
        {"id": mid, "name": mname,
         "image": {"url": f"maps/rdr1-{mode}.jpg", "width": WIDTH, "height": HEIGHT, "attribution": ATTRIBUTION},
         "zoom": -3, "min_zoom": -4, "max_zoom": 1, "metres_per_unit": METRES_PER_PIXEL}
        for mode, (mid, mname) in MAPS.items()
    ]
    game_file.write_text(
        "# Generated by tools/import_jeanropke_rdr1.py for one person's own server. Do not publish.\n"
        + yaml.safe_dump(game, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")

    for rdr_mode, cairn_mode in MODES.items():
        mode_dir = args.out / cairn_mode
        mode_file = mode_dir / "mode.yaml"
        mode = yaml.safe_load(mode_file.read_text(encoding="utf-8"))
        mode["maps"] = [MAPS[rdr_mode][0]]
        cats = sorted(data[cairn_mode].values(),
                      key=lambda b: (["Collectibles", "Missions", "Activities", "Places", "Plants"]
                                     .index(b["category"]["group"]), b["category"]["name"]))
        mode["categories"] = [b["category"] for b in cats]
        mode_file.write_text(yaml.safe_dump(mode, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
        for b in cats:
            path = mode_dir / "markers" / f"{b['category']['id']}.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "# Generated by tools/import_jeanropke_rdr1.py from jeanropke's RDRMap. Personal use only.\n"
                + yaml.safe_dump(b["markers"], sort_keys=False, allow_unicode=True, width=100,
                                 default_flow_style=None), encoding="utf-8")
        total = sum(len(b["markers"]) for b in cats)
        print(f"  {cairn_mode}: {total} markers in {len(cats)} categories")

    if args.tiles_zoom:
        for rdr_mode in MAPS:
            if rdr_mode in tiles:
                stitch(rdr_mode, args.tiles_zoom, images[rdr_mode])
            else:
                print(f"  {images[rdr_mode]}: kept (--retile downloads it again)")
    else:
        print("  no tiles: add assets/maps/rdr1-base.jpg and rdr1-undead.jpg yourself")
    print(f"Done: {args.out}. If that is not your data volume, copy it over packs/rdr1 there. Restart Cairn.")


if __name__ == "__main__":
    main()
