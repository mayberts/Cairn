"""Build the RDR2 Story compendium checklist from a save and the game's text.

Usage:
    curl -sL https://gist.githubusercontent.com/PichotM/4db7cc7fa63cc3d09cd9af9762451ada/raw > /tmp/gxt.txt
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> uv run python tools/import_rdr2_compendium.py SRDR30000 /tmp/gxt.txt packs

Writes packs/rdr2/story/checklists/{animals,fish,horses,plants,weapons,equipment,gangs}.yaml.

Every save holds the whole compendium, done or not: seven lists of entries keyed
by the hash of each entry's own text label (docs/research/rdr2-save-format.md).
The text dump (PichotM's some_gxt_rdr3.txt gist, lines "<hash> = <signed> = <text>")
gives each label's English name. Only the list of entries and their names are
used, both facts about the game; nothing about the player's progress is written.
"""

from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cairn import saves  # noqa: E402

# Section id, menu name, and how its list is recognised: the flag field, plus one
# more field that tells apart the four lists sharing the "discovered" flag.
SECTIONS = [
    ("animals", "Animals", 0x1C495A94, 0x3D86277B),
    ("fish", "Fish", 0x1C495A94, 0xB46D0EF5),
    ("horses", "Horses", 0x1C495A94, 0x7ACCA7EB),
    ("plants", "Plants", 0x1C495A94, None),
    ("weapons", "Weapons", 0xD46AA2A6, None),
    ("equipment", "Equipment", 0x4B93008B, None),
    ("gangs", "Gangs", saves.RDR2_GANG_COUNTERS[0], None),
]

# Labels the text dump lacks, checked against the hash: the compendium's own
# "cmpndm_" texture naming (as the horse breeds' labels are).
EXTRA_NAMES = {
    saves.joaat("cmpndm_devonbull"): "Devon Bull",
    saves.joaat("cmpndm_legendary_cougar"): "Legendary Cougar",
}


# Entries that give away the ending: hidden until the player reveals that far.
SPOILERS = {
    "John's Cattleman Revolver": "ep1",
    "John's Knife": "ep1",
    "The Laramie Gang": "ep1",
    "Micah's Revolver": "ep2",
}


# Legendary animals: the compendium entry also ticks the animal's map marker
# (markers/legendary_animals.yaml), which otherwise ticks from its pelt in the inventory.
LEGENDARY_MARKERS = {
    "legendary-bharati-grizzly-bear": "bear", "legendary-beaver": "beaver", "legendary-big-horn-ram": "big-horn",
    "legendary-boar": "boar", "legendary-buck": "buck", "legendary-tatanka-bison": "buffalo",
    "legendary-bull-gator": "bullgator", "legendary-cougar": "cougar", "legendary-coyote": "coyote",
    "legendary-elk": "elk", "legendary-fox": "fox", "legendary-moose": "moose",
    "legendary-giaguaro-panther": "panther", "legendary-pronghorn": "pronghorn",
    "legendary-white-bison": "white-buffalo", "legendary-wolf": "wolf",
}

# The same for legendary fish: the game enters a fish in the compendium when it is caught
# (COMPENDIUM_FISH_CAUGHT in its fishing script).
LEGENDARY_FISH_MARKERS = {
    "legendary-bluegill": "bluegill", "legendary-bullhead-catfish": "catfish-bullhead",
    "legendary-chain-pickerel": "pickeral-chain", "legendary-channel-catfish": "catfish-channel",
    "legendary-lake-sturgeon": "sturgeon-lake", "legendary-largemouth-bass": "bass-large-mouth",
    "legendary-longnose-gar": "gar-long-nose", "legendary-muskie": "muskie",
    "legendary-northern-pike": "pike-northern", "legendary-perch": "perch",
    "legendary-redfin-pickerel": "pickeral-redfin", "legendary-rock-bass": "bass-rock",
    "legendary-smallmouth-bass": "bass-small-mouth", "legendary-sockeye-salmon": "salmon-sockeye",
    "legendary-steelhead-trout": "trout-steelhead",
}


def text_names(path: Path) -> dict[int, str]:
    names = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(-?0x[0-9A-Fa-f]+) = -?\d+ = (.*)", line)
        if m:
            names[int(m.group(1), 16) & 0xFFFFFFFF] = re.sub(r"~[a-z0-9]*~", "", m.group(2)).strip()
    names.update(EXTRA_NAMES)
    return names


def lists(data: bytes, key: bytes) -> dict[str, list[int]]:
    """Section id -> entry name hashes, in the save's order."""
    pso = saves._Pso(data, key)
    out: dict[str, list[int]] = {}
    for name, (_size, fields) in pso.structs.items():
        if not fields or fields[0][0] != saves.RDR2_NAME:
            continue
        have = {f[0] for f in fields}
        for section, _title, flag, extra in SECTIONS:
            others = {s[3] for s in SECTIONS if s[2] == flag and s[3] and s[3] != extra}
            if flag in have and (extra is None or extra in have) and not (have & others):
                out[section] = [struct.unpack_from(">I", pso.p, s)[0] for s in pso.records(name)]
    return out


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def main(save: Path, gxt: Path, packs: Path) -> None:
    key = saves.rdr2_key()
    if key is None:
        sys.exit("CAIRN_RDR2_SAVE_KEY is not set")
    names = text_names(gxt)
    found = lists(save.read_bytes(), key)
    sections = []
    for section, title, _flag, _extra in SECTIONS:
        hashes = found.get(section)
        if not hashes:
            sys.exit(f"the save has no {title} list")
        items, seen, unnamed = [], set(), []
        for h in hashes:
            if h not in names:
                unnamed.append(f"0x{h:08x}")
                continue
            base = slug(names[h])
            ident = base if base not in seen else f"{base}-{h:08x}"
            seen.add(ident)
            item = {"id": ident, "name": names[h], "save": f"compendium:0x{h:08x}"}
            if names[h] in SPOILERS:
                item["spoiler"] = SPOILERS[names[h]]
            if ident in LEGENDARY_MARKERS:
                item["implies"] = [f"marker:legendary_animals/{LEGENDARY_MARKERS[ident]}"]
            if ident in LEGENDARY_FISH_MARKERS:
                item["implies"] = [f"marker:legendary_fish/{LEGENDARY_FISH_MARKERS[ident]}"]
            items.append(item)
        items.sort(key=lambda i: i["name"].lower())
        sections.append({"id": section, "name": title, "items": items})
        print(f"  {title}: {len(items)} of {len(hashes)}" + (f" (no name for {', '.join(unnamed)})" if unnamed else ""))
    header = (
        "# Generated by tools/import_rdr2_compendium.py: the entries every RDR2 save lists in its\n"
        "# compendium, named from the game's own text (facts about the game; see\n"
        "# docs/research/rdr2-save-format.md). Entries tick from a save upload once the game counts them.\n"
        "# Re-running the importer overwrites this file.\n"
    )
    out = packs / "rdr2" / "story" / "checklists"
    # One checklist per compendium section, as the game's menu shows them. They were one
    # "compendium" checklist at first: previous_ids moves progress saved under it.
    for n, section in enumerate(sections):
        body = {"name": section["name"], "group": "Compendium", "order": 40 + n, "previous_ids": ["compendium"],
                "sections": [section]}
        path = out / f"{section['id']}.yaml"
        path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
        print(f"wrote {path}")
    (out / "compendium.yaml").unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
