"""Give your own Cairn server the Baldur's Gate 3 region maps, from bg3.wiki.

Usage:
    uv run python tools/add_bg3_maps.py PACKS_DIR
    (in the container: python tools/add_bg3_maps.py /data/packs)

PACKS_DIR is the `packs` folder of your Cairn data volume. The BG3 pack declares four image
maps (Wilderness for Act 1, the Underdark, the Shadow-Cursed Lands for Act 2 and Baldur's Gate's
Lower City for Act 3) but ships no images: they are Larian Studios' game textures, which the
bg3.wiki hosts converted to WebP. This downloads them into PACKS_DIR/bg3/assets/bg3-wiki/ and
checks that each has the size game.yaml declares. Restart Cairn afterwards. Running it again
replaces the files.

The images are Larian's art, so they stay in your data volume, for your own personal use
(Larian's Steam EULA allows its image files for personal, non-commercial use): never commit them
(.gitignore covers packs/*/assets/bg3-wiki/), and the Docker image has none. See
docs/research/bg3-sources.md.

It reads bg3.wiki as politely as the importer does: it first checks the site's robots.txt and
stops if an image is disallowed, waits between requests, sends a plain User-Agent, and stops
rather than work round a bot check (a page that isn't a WebP). If it stops, download the
images yourself from the wiki's file pages (https://bg3.wiki/wiki/File:<name>) into the folder.
"""

from __future__ import annotations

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


def main(argv: list[str]) -> None:
    if len(argv) != 1:
        raise SystemExit(__doc__)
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
    print(f"wrote {len(MAPS)} maps to {out}. Restart Cairn.")


if __name__ == "__main__":
    main(sys.argv[1:])
