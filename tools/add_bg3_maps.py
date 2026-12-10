"""Give your own Cairn server the Baldur's Gate 3 region maps, from bg3.wiki.

Usage:
    uv run python tools/add_bg3_maps.py PACKS_DIR [--sharp | --sharp-only]
    (in the container: python tools/add_bg3_maps.py /data/packs [--sharp])

PACKS_DIR is the `packs` folder of your Cairn data volume. The BG3 pack declares four image
maps (Wilderness for Act 1, the Underdark, the Shadow-Cursed Lands for Act 2 and Baldur's Gate's
Lower City for Act 3) but ships no images: they are Larian Studios' game textures, which the
bg3.wiki hosts converted to WebP. This downloads them into PACKS_DIR/bg3/assets/bg3-wiki/ and
checks that each has the size game.yaml declares. Restart Cairn afterwards. Running it again
replaces the files.

The textures are small (the Wilderness is 1438 px wide), so zoomed in they go blocky. --sharp also
builds a "Sharp" style for each map (needs Pillow: `pip install pillow`; `uv run --with pillow`
from a checkout): the texture scaled up 2x and 4x with a Lanczos filter and a light sharpen,
cut into tiles in PACKS_DIR/bg3/assets/bg3-sharp/ and listed in PACKS_DIR/bg3/map-styles.yaml, shown
by default (about 12 MB, under a minute). It adds no detail the texture lacks, only a cleaner look than the
browser's smoothing. --sharp-only builds it from the images already downloaded. The maps stop at
zoom 2 (4x), past which there is nothing more to see.

The images are Larian's art, so they stay in your data volume, for your own personal use
(Larian's Steam EULA allows its image files for personal, non-commercial use): never commit them
(.gitignore covers packs/*/assets/bg3-wiki/ and bg3-sharp/, and packs/*/map-styles.yaml), and the
Docker image has none. See
docs/research/bg3-sources.md.

It reads bg3.wiki as politely as the importer does: it first checks the site's robots.txt and
stops if an image is disallowed, waits between requests, sends a plain User-Agent, and stops
rather than work round a bot check (a page that isn't a WebP). If it stops, download the
images yourself from the wiki's file pages (https://bg3.wiki/wiki/File:<name>) into the folder.
"""

from __future__ import annotations

import math
import struct
import sys
import time
import urllib.request
import urllib.robotparser
from pathlib import Path

SITE = "https://bg3.wiki"
DELAY = 3  # seconds between requests
USER_AGENT = "Cairn map importer (self-hosted progress tracker)"
FOLDER = ("bg3", "assets", "bg3-wiki")
# file name -> (path on the wiki, width, height): as game.yaml's maps declare them
MAPS = {
    "Map_Wilderness_A_Terrain_Tex.webp": ("/w/images/6/61/Map_Wilderness_A_Terrain_Tex.webp", 1438, 1222),
    "Map_Underdark_A_Terrain_Tex.webp": ("/w/images/b/bd/Map_Underdark_A_Terrain_Tex.webp", 896, 896),
    "Map_Shadow-Cursed_Lands_A_Terrain_Tex.webp": ("/w/images/e/ef/Map_Shadow-Cursed_Lands_A_Terrain_Tex.webp", 1408, 1536),
    "Map_Lower_City_A_Terrain_Tex.webp": ("/w/images/7/71/Map_Lower_City_A_Terrain_Tex.webp", 1536, 1024),
}


SHARP_FOLDER = ("bg3", "assets", "bg3-sharp")
TILE = 256
MAX_ZOOM = 2  # 4x the texture's pixels; the maps' max_zoom in game.yaml


def map_id(name: str) -> str:
    """The pack's map id for a texture's file name (Map_Shadow-Cursed_Lands_A_Terrain_Tex.webp)."""
    return name.removeprefix("Map_").removesuffix("_A_Terrain_Tex.webp").lower().replace("_", "-")


def tile_extent(width: int, height: int, zoom: int, tx: int, ty: int) -> tuple[tuple[float, float, float, float], tuple[int, int]] | None:
    """For tile (tx, ty) at this zoom of an image map: the part of the image it shows, as a box of
    image pixels (clipped to the image), and the size in tile pixels of that part. At zoom z a tile
    shows 256/2**z image pixels square, so beyond zoom 0 the image is scaled up. None if the tile
    is outside the image."""
    span = TILE / 2**zoom
    left, top = tx * span, ty * span
    right, bottom = min(left + span, width), min(top + span, height)
    if left >= width or top >= height:
        return None
    return (left, top, right, bottom), (round((right - left) * 2**zoom), round((bottom - top) * 2**zoom))


def tile_grid(width: int, height: int, zoom: int) -> tuple[int, int]:
    """Columns and rows of tiles that cover the image at this zoom."""
    span = TILE / 2**zoom
    return math.ceil(width / span), math.ceil(height / span)


def webp_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a WebP file's bytes, or None if they aren't a WebP."""
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8X":  # extended: 24-bit canvas width and height, each minus one
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    if kind == b"VP8L":  # lossless: 14 bits each, minus one, after a signature byte
        bits = struct.unpack("<I", data[21:25])[0]
        return ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
    if kind == b"VP8 ":  # lossy: 14 bits each in the key frame's header
        w, h = struct.unpack("<HH", data[26:30])
        return (w & 0x3FFF, h & 0x3FFF)
    return None


def allowed(paths: list[str], robots_txt: str) -> list[str]:
    """The paths robots.txt disallows for this tool's User-Agent."""
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(robots_txt.splitlines())
    return [p for p in paths if not parser.can_fetch(USER_AGENT, SITE + p)]


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def build_sharp(source: Path, out: Path) -> int:
    """Cuts one texture into tiles at zoom 0 to MAX_ZOOM, scaling up with Lanczos and, past zoom 0,
    a light sharpen of the colour (not the edges' transparency). Returns the tiles written."""
    from PIL import Image, ImageFilter

    image = Image.open(source).convert("RGBA")
    width, height = image.size
    written = 0
    for zoom in range(MAX_ZOOM + 1):
        cols, rows = tile_grid(width, height, zoom)
        for ty in range(rows):
            for tx in range(cols):
                extent = tile_extent(width, height, zoom, tx, ty)
                if extent is None:
                    continue
                box, size = extent
                part = image.resize(size, Image.Resampling.LANCZOS, box=box)
                if part.getchannel("A").getextrema()[1] == 0:
                    continue  # outside the map
                if zoom:
                    r, g, b, a = part.split()
                    rgb = Image.merge("RGB", (r, g, b)).filter(ImageFilter.UnsharpMask(radius=1.5, percent=60, threshold=2))
                    part = Image.merge("RGBA", (*rgb.split(), a))
                tile = Image.new("RGBA", (TILE, TILE))
                tile.paste(part, (0, 0))
                path = out / str(zoom) / f"{tx}_{ty}.webp"
                path.parent.mkdir(parents=True, exist_ok=True)
                tile.save(path, "WEBP", quality=82, method=4)
                written += 1
    return written


def styles_yaml(existing: str | None) -> str:
    """map-styles.yaml with a default "Sharp" style for each map, keeping the server's other styles."""
    import yaml

    raw = (yaml.safe_load(existing) if existing else None) or {}
    if not isinstance(raw, dict):
        raw = {}
    for name in MAPS:
        mid = map_id(name)
        others = [s for s in raw.get(mid) or [] if isinstance(s, dict) and s.get("id") != "sharp"]
        for other in others:
            other.pop("default", None)
        raw[mid] = [{"id": "sharp", "name": "Sharp", "default": True,
                     "tiles": {"url": f"bg3-sharp/{mid}/{{z}}/{{x}}_{{y}}.webp", "max_zoom": MAX_ZOOM}}, *others]
    head = ("# The Sharp BG3 map styles from tools/add_bg3_maps.py --sharp, for this server only: never commit\n"
            "# this file or assets/bg3-sharp/. Re-running the tool rewrites the Sharp entries.\n")
    return head + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)


def sharpen(packs: Path) -> None:
    try:
        import PIL  # noqa: F401
    except ImportError:
        raise SystemExit("--sharp needs Pillow: `pip install pillow` first (in the container), or run it with "
                         "`uv run --with pillow`")
    import shutil

    folder, out = packs.joinpath(*FOLDER), packs.joinpath(*SHARP_FOLDER)
    missing = [n for n in MAPS if not (folder / n).is_file()]
    if missing:
        raise SystemExit(f"{missing} not in {folder}: run without --sharp-only first")
    shutil.rmtree(out, ignore_errors=True)
    for name in MAPS:
        n = build_sharp(folder / name, out / map_id(name))
        print(f"{map_id(name)}: {n} tiles")
    styles = packs / "bg3" / "map-styles.yaml"
    styles.write_text(styles_yaml(styles.read_text(encoding="utf-8") if styles.is_file() else None), encoding="utf-8")
    print(f"wrote {styles}. Restart Cairn; the style picker under the map switches back to the plain image.")


def main(argv: list[str]) -> None:
    flags = [a for a in argv if a.startswith("--")]
    argv = [a for a in argv if not a.startswith("--")]
    if len(argv) != 1 or set(flags) - {"--sharp", "--sharp-only"} or len(flags) > 1:
        raise SystemExit(__doc__)
    if flags == ["--sharp-only"]:
        return sharpen(Path(argv[0]))
    out = Path(argv[0]).joinpath(*FOLDER)
    refused = allowed([path for path, _, _ in MAPS.values()], get(SITE + "/robots.txt").decode("utf-8", "replace"))
    if refused:
        raise SystemExit(f"bg3.wiki's robots.txt disallows {refused}: not fetching. Download the images by hand.")
    out.mkdir(parents=True, exist_ok=True)
    for n, (name, (path, width, height)) in enumerate(MAPS.items()):
        if n:
            time.sleep(DELAY)
        data = get(SITE + path)
        size = webp_size(data)
        if size is None:
            raise SystemExit(f"{name}: not a WebP image (a bot check, perhaps): not working round it. "
                             f"Download it by hand from {SITE}/wiki/File:{name} into {out}")
        if size != (width, height):
            raise SystemExit(f"{name}: is {size[0]}x{size[1]}, but game.yaml declares {width}x{height}: "
                             "the wiki's file changed; update the pack's map sizes first")
        (out / f"{name}.part").write_bytes(data)
        (out / f"{name}.part").replace(out / name)
        print(f"{name}: {width}x{height}, {len(data) // 1024} KB")
    print(f"wrote {len(MAPS)} maps to {out}.")
    if flags == ["--sharp"]:
        return sharpen(Path(argv[0]))
    print("Restart Cairn.")


if __name__ == "__main__":
    main(sys.argv[1:])
