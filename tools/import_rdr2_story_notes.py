"""Add descriptions to the RDR2 story markers made by import_rdr2_story_collectibles.py.

Usage (after import_rdr2_story_collectibles.py, which overwrites the marker files):
    uv run python tools/import_rdr2_story_notes.py /tmp/rdomap packs [--cache DIR]

Adds `notes` (and a wiki link) to:
    orchids            species description, from jeanropke/RDOMap langs/en.json (Unlicense)
    legendary_animals  the animal's name and area, from the Red Dead Wiki "Legendary Animals" page
    legendary_fish     where it lives and its bait, from the wiki's legendary fish pages
    rock_carvings      where to find it, from the wiki "Rock Carvings" page
    dinosaur_bones     where to find it, from the wiki "Dinosaur Bones" page
    dreamcatchers      where to find it, from the wiki "Dreamcatchers" page

Wiki text is CC BY-SA (https://www.fandom.com/licensing). Files that get wiki
notes say so in their header and are shared under the same licence; their
positions stay Unlicense. Rock carvings are matched by number: the wiki's
order matches RDOMap's at every carving whose clue names a specific place.
Dinosaur bones and dreamcatchers are numbered differently in the two sources,
so BONES and DREAMCATCHERS below map each wiki row to its marker. Each pair was
checked by drawing the markers on Rockstar's map tiles and reading the clue
against the map lettering it refers to (docs/research/rdr2-story-collectibles.md).
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

API = "https://reddead.fandom.com/api.php"
WIKI = "https://reddead.fandom.com/wiki/"
MARKERS = Path("rdr2") / "story" / "markers"

# Our legendary-animal ids -> the animal column on the wiki's RDR2 table.
ANIMALS = {
    "bear": "Grizzly Bear", "beaver": "Beaver", "big-horn": "Bighorn Ram", "boar": "Boar", "buck": "Buck",
    "buffalo": "Bison", "bullgator": "Bullgator", "cougar": "Cougar", "coyote": "Coyote", "elk": "Elk",
    "fox": "Fox", "moose": "Moose", "panther": "Panther", "pronghorn": "Pronghorn",
    "white-buffalo": "White Bison", "wolf": "Wolf",
}
# Our legendary-fish ids -> wiki page names.
FISH = {
    "bass-large-mouth": "Legendary Largemouth Bass", "bass-rock": "Legendary Rock Bass",
    "bass-small-mouth": "Legendary Smallmouth Bass", "bluegill": "Legendary Bluegill",
    "catfish-bullhead": "Legendary Bullhead Catfish", "catfish-channel": "Legendary Channel Catfish",
    "gar-long-nose": "Legendary Longnose Gar", "muskie": "Legendary Muskie", "perch": "Legendary Perch",
    "pickeral-chain": "Legendary Chain Pickerel", "pickeral-redfin": "Legendary Redfin Pickerel",
    "pike-northern": "Legendary Northern Pike", "salmon-sockeye": "Legendary Sockeye Salmon",
    "sturgeon-lake": "Legendary Lake Sturgeon", "trout-steelhead": "Legendary Steelhead Trout",
}

# Wiki "Dinosaur Bones": (state section, row number) -> marker id.
BONES = {
    ("Ambarino", 1): "bone-06", ("Ambarino", 2): "bone-14", ("Ambarino", 3): "bone-15",
    ("Ambarino", 4): "bone-16", ("Ambarino", 5): "bone-17",
    ("Lemoyne", 1): "bone-02", ("Lemoyne", 2): "bone-03",
    ("New Hanover", 1): "bone-23", ("New Hanover", 2): "bone-07", ("New Hanover", 3): "bone-08",
    ("New Hanover", 4): "bone-13", ("New Hanover", 5): "bone-19", ("New Hanover", 6): "bone-18",
    ("New Hanover", 7): "bone-20", ("New Hanover", 8): "bone-21", ("New Hanover", 9): "bone-22",
    ("New Hanover", 10): "bone-01", ("New Hanover", 11): "bone-25", ("New Hanover", 12): "bone-04",
    ("West Elizabeth", 1): "bone-26", ("West Elizabeth", 2): "bone-05", ("West Elizabeth", 3): "bone-24",
    ("New Austin", 1): "bone-11", ("New Austin", 2): "bone-12", ("New Austin", 3): "bone-09",
    ("New Austin", 4): "bone-10", ("New Austin", 5): "bone-28", ("New Austin", 6): "bone-27",
    ("New Austin", 7): "bone-29", ("New Austin", 8): "bone-30",
}
# Wiki "Dreamcatchers": row number -> marker number.
DREAMCATCHERS = {1: 3, 2: 4, 3: 1, 4: 2, 5: 10, 6: 9, 7: 12, 8: 5, 9: 8, 10: 7,
                 11: 19, 12: 17, 13: 18, 14: 16, 15: 15, 16: 13, 17: 11, 18: 6, 19: 20, 20: 14}


def page_link(title: str) -> str:
    return WIKI + urllib.parse.quote(title.replace(" ", "_"), safe="_(),'!.\"")


def plain(text: str) -> str:
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>|<[^>]+>|'''|''", "", text, flags=re.S)
    return re.sub(r"\s+", " ", text).strip()


def wiki(page: str, cache: Path | None) -> tuple[str, int]:
    local = cache / (re.sub(r"[^A-Za-z0-9]+", "_", page) + ".json") if cache else None
    if local and local.is_file():
        data = json.loads(local.read_text(encoding="utf-8"))
    else:
        q = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "wikitext|revid",
                                    "redirects": 1, "format": "json"})
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "Cairn pack importer"})
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
            data = json.loads(r.read())
        if local:
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text(json.dumps(data), encoding="utf-8")
    return data["parse"]["wikitext"]["*"], data["parse"]["revid"]


def table_rows(text: str) -> list[list[str]]:
    rows = []
    for chunk in re.split(r"\n\|-[^\n]*", text)[1:]:
        cells = []
        for line in chunk.splitlines():
            if line.startswith("|") and not line.startswith("|}"):
                cells += [c.strip() for c in line[1:].split("||")]
        if cells:
            rows.append(cells)
    return rows


def load(packs: Path, category: str) -> tuple[str, list[dict]]:
    path = packs / MARKERS / f"{category}.yaml"
    text = path.read_text(encoding="utf-8")
    head = "".join(line + "\n" for line in text.splitlines() if line.startswith("#"))
    head = re.sub(r"# Notes adapted from the Red Dead Wiki.*", "", head, flags=re.S)  # re-runs replace it
    return head, yaml.safe_load(text) or []


def save(packs: Path, category: str, head: str, markers: list[dict], credit: str | None) -> None:
    if credit:
        head += (f"# Notes adapted from the Red Dead Wiki ({credit}), CC BY-SA; this file is shared under\n"
                 "# the same licence (positions: as above). Added by tools/import_rdr2_story_notes.py.\n")
    path = packs / MARKERS / f"{category}.yaml"
    path.write_text(head + yaml.safe_dump(markers, sort_keys=False, allow_unicode=True, width=100,
                                          default_flow_style=None), encoding="utf-8")
    print(f"  {path}: notes on {sum(1 for m in markers if m.get('notes'))} of {len(markers)}")


def with_note(marker: dict, notes: str, link: str | None) -> dict:
    out = {k: v for k, v in marker.items() if k not in ("notes", "links")}
    out["notes"] = notes
    if link:
        out["links"] = [link]
    return out


def orchids(rdomap: Path, packs: Path) -> None:
    en = json.loads((rdomap / "langs" / "en.json").read_text(encoding="utf-8"))
    head, markers = load(packs, "orchids")
    out = []
    for m in markers:
        slug = re.sub(r"-\d+$", "", m["id"]).replace("-", "_")
        desc = en.get(f"map.singleplayer.sp_orchid_{slug}.desc", "")
        out.append(with_note(m, desc, None) if desc else m)
    save(packs, "orchids", head, out, None)


def legendary_animals(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Legendary Animals", cache)
    section = text[text.index("==''Red Dead Redemption 2''=="):text.index("==''Red Dead Online''==")]
    table = section[section.index("{|"):section.index("|}") + 2]
    by_animal = {}
    for cells in table_rows(table):
        target = re.match(r"\[\[([^\]|]+)", cells[0])
        animal, name, where = plain(cells[0]), plain(cells[1]), plain(cells[2])
        # Unlock missions are story spoilers; a challenge is not.
        unlock = plain(cells[3]) if len(cells) > 3 and "Challenge" in cells[3] else ""
        by_animal[animal] = (target.group(1) if target else animal, name, where, unlock)
    head, markers = load(packs, "legendary_animals")
    out = []
    for m in markers:
        page, name, where, unlock = by_animal[ANIMALS[m["id"]]]
        called = f"Known as {name}. " if name else ""
        area = where[0].lower() + where[1:] if where.split(" ")[0] in ("North", "South", "East", "West") else f"around {where}"
        after = f" Appears after {unlock}." if unlock else ""
        out.append(with_note(m, f"{called}Roams {area}.{after} Use Eagle Eye to follow its three clues.",
                             page_link(page)))
    save(packs, "legendary_animals", head, out, f'"Legendary Animals", revision {rev}')


def legendary_fish(packs: Path, cache: Path | None) -> None:
    fishing, frev = wiki("Fishing", cache)
    species = fishing[fishing.index("==Species=="):fishing.index("==Locations==")]
    bait = {}
    for cells in table_rows(species):
        if len(cells) >= 6:
            bait[plain(cells[4])] = plain(cells[5])
    head, markers = load(packs, "legendary_fish")
    out, revs = [], [f'"Fishing" ({frev})']
    for m in markers:
        page = FISH[m["id"]]
        text, rev = wiki(page, cache)
        revs.append(f"{page.removeprefix('Legendary ')} ({rev})")
        loc = re.search(r"\|\s*loc\s*=\s*(.+)", text)
        where = plain(loc.group(1)) if loc else ""
        parts = [f"Lives in: {where}." if where else "", f"Bait: {bait[page]}." if page in bait else "",
                 "Needs the legendary fishing map and special lures from the stranger mission A Fisher of Fish."]
        out.append(with_note(m, " ".join(p for p in parts if p), page_link(page)))
    save(packs, "legendary_fish", head, out, "pages " + ", ".join(revs))


def rock_carvings(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Rock Carvings", cache)
    rows = [c for c in table_rows(text[text.index("Locations"):]) if c and c[0].isdigit()]
    head, markers = load(packs, "rock_carvings")
    if len(rows) != len(markers):
        raise SystemExit(f"wiki lists {len(rows)} rock carvings, the pack has {len(markers)}")
    out = [with_note(m, plain(row[-1]), page_link("Rock Carvings")) for m, row in zip(markers, rows)]
    save(packs, "rock_carvings", head, out, f'"Rock Carvings", revision {rev}')


def matched(packs: Path, category: str, page: str, rev: int, clues: dict[str, str]) -> None:
    head, markers = load(packs, category)
    if set(clues) != {m["id"] for m in markers}:
        raise SystemExit(f"{category}: the wiki rows no longer cover the markers one to one")
    out = [with_note(m, clues[m["id"]], page_link(page)) for m in markers]
    save(packs, category, head, out, f'"{page}", revision {rev}')


def dinosaur_bones(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Dinosaur Bones", cache)
    clues = {}
    for state, body in re.findall(r"^===\s*([^=]+?)\s*===\s*$(.*?)(?=^==|\Z)", text, flags=re.M | re.S):
        for cells in table_rows(body):
            if cells[0].isdigit():
                clues[BONES[(state, int(cells[0]))]] = f"{plain(cells[1])}: {plain(cells[-1])}"
    matched(packs, "dinosaur_bones", "Dinosaur Bones", rev, clues)


def dreamcatchers(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Dreamcatchers", cache)
    rows = [c for c in table_rows(text[text.index("==Locations=="):]) if c and c[0].isdigit()]
    clues = {f"dreamcatcher-{DREAMCATCHERS[int(c[0])]:02d}": f"{plain(c[1])}: {plain(c[-1])}" for c in rows}
    matched(packs, "dreamcatchers", "Dreamcatchers", rev, clues)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rdomap", type=Path)
    ap.add_argument("packs", type=Path)
    ap.add_argument("--cache", type=Path, help="keep fetched wiki pages here and reuse them")
    args = ap.parse_args()
    orchids(args.rdomap, args.packs)
    legendary_animals(args.packs, args.cache)
    legendary_fish(args.packs, args.cache)
    rock_carvings(args.packs, args.cache)
    dinosaur_bones(args.packs, args.cache)
    dreamcatchers(args.packs, args.cache)


if __name__ == "__main__":
    main()
