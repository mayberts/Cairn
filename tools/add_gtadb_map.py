# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "pyyaml>=6"]
# ///
"""Give your own Cairn server a sharp GTA VI map: gtadb.org's map of Leonida at full detail.

Usage:
    uv run tools/add_gtadb_map.py PACKS_DIR [--cache DIR] [--zip FILE]
    (in the container: pip install pillow, then python tools/add_gtadb_map.py /data/packs)

PACKS_DIR is the `packs` folder of your Cairn data volume. The GTA VI pack's map is one
overview image from the GTA Wiki, about 7 m to a pixel. The wiki also hosts the same map
(gtadb.org's, CC BY 4.0) as 320 detailed tiles at about 0.5 m to a pixel (21 MB). This
downloads them, cuts them into a Leaflet tile pyramid in PACKS_DIR/gta6/assets/gtadb/
(zooms 0 to 3, about 0.85 m to a pixel at the deepest), and adds a "Detailed" style to
PACKS_DIR/gta6/map-styles.yaml, shown by default. Restart Cairn afterwards. Running it
again rebuilds the tiles.

The tiles are the wiki's images, so they stay in your data volume: never commit them
(.gitignore covers packs/*/assets/gtadb/). They're credited the same way as the overview
(see docs/research/gta6-sources.md). --cache DIR keeps the downloaded tiles and reuses them.

--zip FILE uses a zip of the wiki's tiles (GTA6_map_z6_<column>_<row>.webp) instead of
downloading them. The wiki's image server puts some networks behind a Cloudflare check that
only a browser passes; from those, get the zip from a machine that can download the tiles.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

API = "https://gta.fandom.com/api.php"
SOURCE_PREFIX = "GTA6_map_z6_"  # GTA6_map_z6_<column>_<row>.webp, row 0 at the top
SOURCE_TILE = 2048  # wiki map units per source tile; the z6 tiles are 1 unit to a pixel
MAP_UNITS = (34816, 45056)  # the wiki map's mapBounds, width and height in units
IMAGE_SCALE = 13.6  # units per pixel of the pack's overview image (2560 x 3313)
IMAGE_SIZE = (2560, 3313)
MAX_ZOOM = 3  # deepest zoom built: 2**3 tile pixels per image pixel, 1.7 units each
TILE = 256
STYLE_ID = "detailed"
MAP_ID = "leonida"
UA = {"User-Agent": "Cairn map tile importer"}


def tile_counts(zoom: int) -> tuple[int, int]:
    """Columns and rows of 256-pixel tiles that cover the image at this zoom."""
    return (math.ceil(IMAGE_SIZE[0] * 2**zoom / TILE), math.ceil(IMAGE_SIZE[1] * 2**zoom / TILE))


def units_per_pixel(zoom: int) -> float:
    return IMAGE_SCALE / 2**zoom


def source_name(name: str) -> tuple[int, int] | None:
    """(column, row) of a wiki z6 tile's file name, or None for any other file."""
    m = re.fullmatch(re.escape(SOURCE_PREFIX) + r"(\d+)_(\d+)\.webp", name)
    return (int(m[1]), int(m[2])) if m else None


def list_sources() -> dict[tuple[int, int], tuple[str, int]]:
    """{(column, row): (url, size)} for every z6 tile the wiki has."""
    found: dict[tuple[int, int], tuple[str, int]] = {}
    params = {"action": "query", "list": "allimages", "aiprefix": SOURCE_PREFIX, "ailimit": "500",
              "aiprop": "url|size", "format": "json"}
    while True:
        req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers=UA)
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
        for image in data["query"]["allimages"]:
            where = source_name(image["name"])
            if where:
                found[where] = (image["url"], image["size"])
        if "continue" not in data:
            return found
        params.update(data["continue"])


def download(sources: dict[tuple[int, int], tuple[str, int]], cache: Path) -> dict[tuple[int, int], Path]:
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    for i, ((col, row), (url, size)) in enumerate(sorted(sources.items()), 1):
        path = cache / f"{col}_{row}.webp"
        if not (path.is_file() and path.stat().st_size == size):
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as resp:
                path.with_suffix(".part").write_bytes(resp.read())
            path.with_suffix(".part").replace(path)
        files[(col, row)] = path
        if i % 40 == 0 or i == len(sources):
            print(f"  {i}/{len(sources)} source tiles")
    return files


def from_zip(archive: Path, cache: Path) -> dict[tuple[int, int], Path]:
    """The source tiles in a zip, unpacked into cache: {(column, row): path}."""
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            where = None if info.is_dir() else source_name(info.filename.rsplit("/", 1)[-1])
            if where:
                path = cache / f"{where[0]}_{where[1]}.webp"
                path.write_bytes(z.read(info))
                files[where] = path
    return files


def spans(start: float, end: float, step: float) -> range:
    """Indexes of the step-sized cells that [start, end) touches."""
    return range(int(start // step), math.ceil(end / step))


def build_deepest(files: dict[tuple[int, int], Path], out: Path) -> int:
    """Cuts the source tiles into MAX_ZOOM tiles; returns how many were written."""
    from PIL import Image

    s = units_per_pixel(MAX_ZOOM)
    cols, rows = tile_counts(MAX_ZOOM)
    width_px = round(MAP_UNITS[0] / s)
    decoded: dict[tuple[int, int], Image.Image] = {}
    written = 0
    for ty in range(rows):
        top, bottom = ty * TILE * s, min((ty + 1) * TILE * s, MAP_UNITS[1])
        if top >= bottom:
            break
        band = Image.new("RGBA", (cols * TILE, TILE))
        need = spans(top, bottom, SOURCE_TILE)
        for key in [k for k in decoded if k[1] not in need]:
            del decoded[key]
        for r in need:
            for c in spans(0, MAP_UNITS[0], SOURCE_TILE):
                if (c, r) not in files:
                    continue  # no source tile here (open sea): the overview image shows through
                if (c, r) not in decoded:
                    decoded[(c, r)] = Image.open(files[(c, r)]).convert("RGB")
                # This source tile's share of the band, in output pixels (rounded the same way
                # on both sides of every edge, so neighbours meet without a seam).
                x0, x1 = round(c * SOURCE_TILE / s), min(round((c + 1) * SOURCE_TILE / s), width_px)
                y0 = round(max(top, r * SOURCE_TILE) / s)
                y1 = round(min(bottom, (r + 1) * SOURCE_TILE) / s)
                if x1 <= x0 or y1 <= y0:
                    continue
                box = (x0 * s - c * SOURCE_TILE, y0 * s - r * SOURCE_TILE,
                       x1 * s - c * SOURCE_TILE, y1 * s - r * SOURCE_TILE)
                box = tuple(min(max(v, 0.0), float(SOURCE_TILE)) for v in box)
                part = decoded[(c, r)].resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS, box=box)
                band.paste(part, (x0, y0 - ty * TILE))
        for tx in range(cols):
            tile = band.crop((tx * TILE, 0, (tx + 1) * TILE, TILE))
            if tile.getchannel("A").getextrema()[1] == 0:
                continue  # nothing here
            save(tile, out / str(MAX_ZOOM) / f"{tx}_{ty}.webp")
            written += 1
        if ty % 10 == 0 or ty == rows - 1:
            print(f"  zoom {MAX_ZOOM}: row {ty + 1}/{rows}")
    return written


def build_lower(out: Path, zoom: int) -> int:
    """Each tile at this zoom from the four beneath it; returns how many were written."""
    from PIL import Image

    cols, rows = tile_counts(zoom)
    written = 0
    for ty in range(rows):
        for tx in range(cols):
            canvas = Image.new("RGBA", (2 * TILE, 2 * TILE))
            any_child = False
            for dx in (0, 1):
                for dy in (0, 1):
                    child = out / str(zoom + 1) / f"{2 * tx + dx}_{2 * ty + dy}.webp"
                    if child.is_file():
                        with Image.open(child) as im:
                            canvas.paste(im.convert("RGBA"), (dx * TILE, dy * TILE))
                        any_child = True
            if any_child:
                save(canvas.resize((TILE, TILE), Image.Resampling.LANCZOS), out / str(zoom) / f"{tx}_{ty}.webp")
                written += 1
    return written


def save(tile, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if tile.getchannel("A").getextrema()[0] == 255:
        tile = tile.convert("RGB")
    tile.save(path, "WEBP", quality=85, method=4)


def styles_yaml(existing: str | None) -> str:
    """map-styles.yaml with the Detailed style for Leonida, keeping any other styles in it."""
    import yaml

    raw = (yaml.safe_load(existing) if existing else None) or {}
    if not isinstance(raw, dict):
        raw = {}
    others = [s for s in raw.get(MAP_ID) or [] if isinstance(s, dict) and s.get("id") != STYLE_ID]
    for s in others:
        s.pop("default", None)
    raw[MAP_ID] = [{
        "id": STYLE_ID,
        "name": "Detailed",
        "default": True,
        "tiles": {"url": "gtadb/{z}/{x}_{y}.webp", "max_zoom": MAX_ZOOM, "attribution": ""},
    }, *others]
    head = ("# Detailed GTA VI tiles from tools/add_gtadb_map.py, for this server only: never commit\n"
            "# this file or assets/gtadb/. Re-running the tool rewrites the Leonida entry.\n")
    return head + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packs", type=Path, help="the packs folder of your Cairn data volume")
    ap.add_argument("--cache", type=Path, help="keep the downloaded tiles here")
    ap.add_argument("--zip", type=Path, help="use this zip of the wiki's tiles instead of downloading them")
    args = ap.parse_args()
    try:
        import PIL  # noqa: F401
    except ImportError:
        sys.exit("this needs Pillow: `pip install pillow` first (in the container), or run it with `uv run`")
    game_dir = args.packs / "gta6"
    if not (game_dir / "game.yaml").is_file():
        sys.exit(f"{game_dir} has no game.yaml: point this at the packs folder that holds gta6/")
    cache = args.cache or Path.cwd() / ".gtadb-cache"
    if args.zip:
        files = from_zip(args.zip, cache)
        if len(files) < 300:
            sys.exit(f"{args.zip} has only {len(files)} of the wiki's tiles (expected 320); nothing was changed")
    else:
        print("  listing the wiki's tiles…")
        sources = list_sources()
        if len(sources) < 300:
            sys.exit(f"the wiki listed only {len(sources)} tiles (expected 320); nothing was changed")
        try:
            files = download(sources, cache)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                sys.exit("the wiki's image server refused the download (403; from some networks it asks for a "
                         "browser check). Use --zip with the tiles from a machine that can download them. "
                         "Nothing was changed.")
            raise
    out = game_dir / "assets" / "gtadb"
    shutil.rmtree(out, ignore_errors=True)
    counts = {MAX_ZOOM: build_deepest(files, out)}
    for zoom in range(MAX_ZOOM - 1, -1, -1):
        counts[zoom] = build_lower(out, zoom)
    styles = game_dir / "map-styles.yaml"
    styles.write_text(styles_yaml(styles.read_text(encoding="utf-8") if styles.is_file() else None), encoding="utf-8")
    print(f"  {sum(counts.values())} tiles in {out}; wrote {styles}.")
    print("  Restart Cairn. The map shows the Detailed style; the style picker switches back to the image.")
    if not args.cache:
        shutil.rmtree(cache, ignore_errors=True)


if __name__ == "__main__":
    main()
