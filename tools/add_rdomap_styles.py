"""Add RDOMap's Dark and Black map styles to your own Cairn server's RDR2 map.

Usage:
    uv run python tools/add_rdomap_styles.py PACKS_DIR [--detailed] [--cache DIR] [--zip FILE]

PACKS_DIR is the `packs` folder of your Cairn data volume. This downloads the map
tile archive that RDOMap (https://github.com/jeanropke/RDOMap) offers for download,
copies only its "darkmode" and "black" tiles to PACKS_DIR/rdr2/assets/rdomap/, and
writes PACKS_DIR/rdr2/map-styles.yaml so the map's style picker lists them. Restart
Cairn afterwards. Running it again replaces both.

**Personal use only.** The Dark tiles are credited to TDLCTV and the Black tiles to
AdamNortonUK, with no licence stated, so they are used here for one person's own
server: never commit them, publish them or bake them into an image. Cairn's pack
upgrades never ship or replace map-styles.yaml or these tiles.

--detailed also copies the archive's "Detailed" tiles. Those are rdr2map.com's
(MapGenie), whose terms don't allow reuse: this is the owner's own choice, for
their own server only, and the style is credited to rdr2map.com on the map. Never
commit or publish them (CLAUDE.md). Without --detailed, a re-run removes them.
See docs/research/jeanropke-data.md.

--cache DIR keeps the downloaded archive (120 MB) and reuses it; --zip FILE uses an
archive you downloaded yourself.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
import zipfile
from pathlib import Path

ARCHIVE = "https://map-tiles.b-cdn.net/files/rdr3%20tiles%20-%20webp.zip"
# Archive folder -> (style id, name, attribution, map background behind the tiles)
STYLES = {
    "darkmode": ("dark", "Dark", '<a href="https://github.com/TDLCTV" target="_blank" rel="noopener">TDLCTV</a>'
                 ' via <a href="https://github.com/jeanropke/RDOMap" target="_blank" rel="noopener">RDOMap</a>', "#3d3d3d"),
    "black": ("black", "Black", '<a href="https://github.com/AdamNortonUK" target="_blank" rel="noopener">AdamNortonUK</a>'
              ' via <a href="https://github.com/jeanropke/RDOMap" target="_blank" rel="noopener">RDOMap</a>', "#000000"),
}
# rdr2map.com's tiles: only with --detailed, for the server owner's own use (CLAUDE.md)
DETAILED = ("detailed", "Detailed", '<a href="https://rdr2map.com/" target="_blank" rel="noopener">RDR2Map</a>'
            ' (personal use) via <a href="https://github.com/jeanropke/RDOMap" target="_blank" rel="noopener">RDOMap</a>',
            "#d2b790")


def fetch_archive(cache: Path | None) -> Path:
    target = (cache or Path.cwd() / ".rdomap-cache") / "rdr3-tiles-webp.zip"
    if target.is_file() and zipfile.is_zipfile(target):
        print(f"  using {target}")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"  downloading {ARCHIVE} (about 120 MB)…")
    req = urllib.request.Request(ARCHIVE, headers={"User-Agent": "Cairn map style importer"})
    with urllib.request.urlopen(req, timeout=120) as resp, target.with_suffix(".part").open("wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    target.with_suffix(".part").replace(target)
    return target


def extract(archive: Path, game_dir: Path, detailed: bool = False) -> dict[str, int]:
    """Copies webp/<style>/<z>/<x>_<y>.webp for the chosen styles; returns tiles per style."""
    import shutil

    wanted = {**STYLES, **({"detailed": DETAILED} if detailed else {})}
    counts = dict.fromkeys(wanted, 0)
    if not detailed:  # a re-run without --detailed takes them away again
        shutil.rmtree(game_dir / "assets" / "rdomap" / "detailed", ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            parts = info.filename.split("/")
            if info.is_dir() or len(parts) != 4 or parts[0] != "webp" or parts[1] not in wanted:
                continue
            zoom, name = parts[2], parts[3]
            if not zoom.isdigit() or not name.endswith(".webp") or "/" in name or ".." in name:
                continue
            dest = game_dir / "assets" / "rdomap" / parts[1] / zoom / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(info))
            counts[parts[1]] += 1
    return counts


def styles_yaml(detailed: bool = False) -> str:
    lines = [
        "# Written by tools/add_rdomap_styles.py for this server only. Personal use:",
        "# never commit or publish this file or assets/rdomap/ (see the tool's notes).",
        "# Cairn's pack upgrades leave both alone. Re-running the tool rewrites this file.",
        "world:",
    ]
    for folder, (sid, name, attribution, background) in {**STYLES, **({"detailed": DETAILED} if detailed else {})}.items():
        lines += [
            f"  - id: {sid}",
            f"    name: {name}",
            f'    background: "{background}"',
            "    tiles:",
            f"      url: rdomap/{folder}/{{z}}/{{x}}_{{y}}.webp",
            f"      attribution: '{attribution}'",
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packs", type=Path, help="the packs folder of your Cairn data volume")
    ap.add_argument("--detailed", action="store_true",
                    help="also copy the Detailed tiles (rdr2map.com's; your own server, personal use only)")
    ap.add_argument("--cache", type=Path, help="keep the downloaded archive here")
    ap.add_argument("--zip", type=Path, help="use this archive instead of downloading it")
    args = ap.parse_args()
    game_dir = args.packs / "rdr2"
    if not (game_dir / "game.yaml").is_file():
        sys.exit(f"{game_dir} has no game.yaml: point this at the packs folder that holds rdr2/")
    archive = args.zip or fetch_archive(args.cache)
    counts = extract(archive, game_dir, args.detailed)
    if not all(counts.values()):
        sys.exit(f"the archive didn't have the expected tiles ({counts}); nothing was configured")
    (game_dir / "map-styles.yaml").write_text(styles_yaml(args.detailed), encoding="utf-8")
    names = {**STYLES, "detailed": DETAILED}
    for folder, n in counts.items():
        print(f"  {names[folder][1]}: {n} tiles in {game_dir / 'assets' / 'rdomap' / folder}")
    print(f"  wrote {game_dir / 'map-styles.yaml'}. Restart Cairn, then pick the style under the map controls.")


if __name__ == "__main__":
    main()
