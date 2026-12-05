"""Build the Grand Theft Auto V collectible checklists from the GTA Wiki.

Usage:
    mkdir -p /tmp/gta5 && W='https://gta.fandom.com/api.php?action=parse&prop=wikitext|revid&format=json&redirects=1&page='
    for p in Letter_Scraps/locations Spaceship_Parts/locations Stunt_Jumps_in_GTA_V Epsilon_Tract \\
        Nuclear_Waste/locations Submarine_Pieces/locations Peyote_Plants_in_GTA_V; do
        curl -s "${W}${p}" > "/tmp/gta5/$(echo "$p" | tr / _).json"; done
    uv run python tools/import_gta5_collectibles.py /tmp/gta5 packs

Writes one checklist per collectible in packs/gta5/story/checklists/: letter scraps,
spaceship parts and stunt jumps (50 each), Epsilon tracts (10), nuclear waste (30),
submarine pieces (30) and peyote plants (27, plus the 7 golden ones), numbered as the wiki
numbers them, with where to find each one. Ticked by hand (no map, and saves aren't read). GTA Wiki text is licensed CC BY-SA
(https://www.fandom.com/licensing); see docs/research/gta5-sources.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

WIKI = "https://gta.fandom.com/wiki/"
# Checklists whose entries have map pins, in a category named like the checklist.
PINNED = {"letter-scraps", "spaceship-parts", "epsilon-tracts", "nuclear-waste", "submarine-pieces"}


def clean(text: str) -> str:
    """Wiki markup to plain text: links to their label, no files, refs or templates."""
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text)
    text = re.sub(r"\{\{Small\|([^{}]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:file|image):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"<br\s*/?>", " ", text)
    text = text.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", text).strip()


def page(path: Path) -> tuple[str, str, int]:
    p = json.loads(path.read_text())["parse"]
    return p["title"], p["wikitext"]["*"], p["revid"]


def rows(wikitext: str, after: str = "") -> list[list[str]]:
    """The cells of each row of the first table after `after`, as raw wikitext."""
    start = wikitext.index("{|", wikitext.index(after))
    table = wikitext[start:wikitext.index("\n|}", start)]
    out = []
    for row in table.split("\n|-")[1:]:
        cells = [line[1:] for line in row.strip("\n").split("\n") if line.startswith("|") and not line.startswith("|-")]
        if cells:
            out.append(cells)
    return out


def numbered(cells: list[list[str]], what: str, total: int = 50) -> list[list[str]]:
    nums = [int(re.match(r"\s*(\d+)", c[0]).group(1)) for c in cells]
    if nums != list(range(1, total + 1)):
        raise SystemExit(f"{what}: expected rows 1-{total}, got {nums}")
    return cells


def location_list(wikitext: str, prefix: str, label: str, total: int = 50) -> list[dict]:
    """Letter scraps, spaceship parts, nuclear waste, submarine pieces: number, description, image, map."""
    return [{"id": f"{prefix}-{n:02d}", "name": f"{label} {n}", "notes": clean(c[1])}
            for n, c in enumerate(numbered(rows(wikitext), label, total), 1)]


def epsilon_tracts(wikitext: str) -> list[dict]:
    """The ten tracts, collected in order: Marnie's clue, then where it is."""
    cells = rows(wikitext, "==The Tracts==")
    if len(cells) != 10:
        raise SystemExit(f"Epsilon tracts: expected 10 rows, got {len(cells)}")
    return [{"id": f"tract-{n:02d}", "name": f"Epsilon tract {n}",
             "notes": f"Clue: {clean(re.sub(r'<[^>]+>', '', c[0]))} {clean(c[1])}"} for n, c in enumerate(cells, 1)]


def peyote_plants(wikitext: str) -> list[dict]:
    """Two sections: the 27 plants ("N. Land|Sea|Air") and the 7 golden ones ("N. Sunday")."""
    plants = []
    for n, c in enumerate(numbered(rows(wikitext, "==Locations=="), "Peyote plant", 27), 1):
        kind = re.match(r"\s*\d+\.\s*(Land|Sea|Air)\b", c[0])
        if not kind:
            raise SystemExit(f"Peyote plant {n}: no type in {c[0]!r}")
        plants.append({"id": f"peyote-{n:02d}", "name": f"Peyote plant {n} ({kind.group(1).lower()})",
                       "notes": clean(c[1])})
    golden = []
    for n, c in enumerate(numbered(rows(wikitext, "==Hidden Bonus"), "Golden peyote", 7), 1):
        day = re.match(r"\s*\d+\.\s*(\w+day)\b", c[0])
        if not day:
            raise SystemExit(f"Golden peyote {n}: no day in {c[0]!r}")
        first = ("They appear after 100% completion, The Last One and all 27 plants; eat them in order, "
                 "Sunday to Saturday. " if n == 1 else "")
        golden.append({"id": f"golden-{n}", "name": f"Golden peyote {n}: {day.group(1)}",
                       "notes": f"{first}{clean(c[1])}. Only on its day, 5:30 to 8:00 in snow or fog."})
    return [
        {"id": "plants", "name": "Peyote plants", "items": plants},
        {"id": "golden", "name": "Golden peyote plants", "items": golden},
    ]


def stunt_jumps(wikitext: str) -> list[dict]:
    """Stunt jumps: number and image, the ramp, the area and map image, where to land."""
    items = []
    for n, c in enumerate(numbered(rows(wikitext), "Stunt jump"), 1):
        area = clean(c[2])
        items.append({"id": f"jump-{n:02d}", "name": f"Stunt jump {n}: {area}",
                      "notes": f"{clean(c[1])} Land: {clean(c[3])}"})
    return items


def write(path: Path, title: str, rev: int, name: str, order: int, items: list[dict],
          sections: list[dict] | None = None) -> None:
    sections = sections or [{"id": "all", "name": name, "items": items}]
    for sec in sections:
        for it in sec["items"]:
            it["links"] = [WIKI + title.replace(" ", "_")]
    header = (
        "# Generated by tools/import_gta5_collectibles.py from the GTA Wiki page\n"
        f'# "{title}" (revision {rev}), CC BY-SA:\n'
        f"# {WIKI}{title.replace(' ', '_')}\n"
        "# This file is adapted from that page and shared under the same licence (CC BY-SA).\n"
        "# Re-running the importer overwrites this file.\n"
    )
    body = {"name": name, "group": "Collectibles", "order": order}
    if path.stem in PINNED:  # its map pins (tools/import_gta5_map_pins.py) are its entries
        body["markers"] = path.stem.replace("-", "_")
    body["sections"] = sections
    path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=120))
    print(f"wrote {path}: {sum(len(sec['items']) for sec in sections)} entries")


def main(src: Path, packs: Path) -> None:
    out = packs / "gta5" / "story" / "checklists"
    for file, stem, name, order, build in (
        ("Letter_Scraps_locations", "letter-scraps", "Letter scraps", 20,
         lambda t: location_list(t, "scrap", "Letter scrap")),
        ("Spaceship_Parts_locations", "spaceship-parts", "Spaceship parts", 21,
         lambda t: location_list(t, "part", "Spaceship part")),
        ("Stunt_Jumps_in_GTA_V", "stunt-jumps", "Stunt jumps", 22, stunt_jumps),
        ("Epsilon_Tract", "epsilon-tracts", "Epsilon tracts", 23, epsilon_tracts),
        ("Nuclear_Waste_locations", "nuclear-waste", "Nuclear waste", 24,
         lambda t: location_list(t, "waste", "Nuclear waste", 30)),
        ("Submarine_Pieces_locations", "submarine-pieces", "Submarine pieces", 25,
         lambda t: location_list(t, "piece", "Submarine piece", 30)),
        ("Peyote_Plants_in_GTA_V", "peyote-plants", "Peyote plants", 26, None),
    ):
        title, text, rev = page(src / f"{file}.json")
        if build is None:
            write(out / f"{stem}.yaml", title, rev, name, order, [], sections=peyote_plants(text))
        else:
            write(out / f"{stem}.yaml", title, rev, name, order, build(text))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
