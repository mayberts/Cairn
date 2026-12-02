"""Build the RDR2 story treasure-hunt checklist and approximate map pins.

Usage:
    git clone --depth 1 https://github.com/jeanropke/RDOMap /tmp/RDOMap
    uv run python tools/import_rdr2_treasure.py /tmp/RDOMap packs

Writes:
    packs/rdr2/story/checklists/treasure.yaml   every step of the 8 hunts (tracked)
    packs/rdr2/story/markers/treasure.yaml      a pin per step whose place has a position

No open source has exact positions for story treasure (see
docs/research/rdr2-story-collectibles.md). The steps and clues are adapted
from the Red Dead Wiki's treasure map pages (CC BY-SA; revisions below). A pin
sits on the named place the wiki gives, using a position for that place from
jeanropke/RDOMap's data (Unlicense): an in-game label, a point of interest, or
one of its Red Dead Online points named after the place. So pins mark the
area to search, not the exact spot. Steps whose place has no position are
checklist-only.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

WIKI = "https://reddead.fandom.com/wiki/"
# Wiki pages and the revisions the text was adapted from.
PAGES = {
    "jack-hall-gang": ("Jack_Hall_Gang_Map", 468401),
    "high-stakes": ("High_Stakes_Treasure_Map", 466880),
    "poisonous-trail": ("Poisonous_Trail_Treasure_Map", 466956),
    "landmarks-of-riches": ("Landmarks_of_Riches_Map", 467025),
    "le-tresor-des-morts": ("Le_Tresor_des_Morts_Map", 466961),
    "elemental-trail": ("The_Elemental_Trail_Map", 468390),
    "mended-map": ("Mended_Map", 466867),
    "sketched-map": ("Sketched_Map", 470182),
}

# (hunt id, hunt name, spoiler level or None, [(step id, step name, clue, anchors)])
# anchors: RDOMap (file, key) pairs whose positions are averaged; [] = no pin.
HUNTS = [
    ("jack-hall-gang", "Jack Hall Gang", None, [
        ("map-1", "Map 1", "Buy it from Maximo, a treasure hunter met near Flatneck Station from Chapter 2 "
         "(stranger mission All That Glitters). A fence sells it later if you miss him.",
         [("gfh.json", "gfh_flatneck_station")]),
        ("map-2", "Map 2", "At Caliban's Seat, south-west of Valentine.", [("encounters.json", "calibans_seat")]),
        ("map-3", "Map 3", "Cotorra Springs, in a rock formation in the western part of the glade.",
         [("items.json", "cotorra_springs")]),
        ("treasure", "Treasure", "Under a rock on the small island in the middle of the lake at O'Creagh's Run. "
         "Two gold bars.", [("treasures.json", "ocreaghs_run_treasure")]),
    ]),
    ("high-stakes", "High Stakes", None, [
        ("map-1", "Map 1", "From a treasure hunter in a random encounter between Diablo Ridge and Riggs Station, "
         "after All That Glitters has started. A fence sells it if you let him go several times.", []),
        ("map-2", "Map 2", "Behind the waterfall at Cumberland Falls.",
         [("encounters.json", "cumberland_falls"), ("items.json", "cumberland_falls")]),
        ("map-3", "Map 3", "Inside the log bridge between the island and the shore at Barrow Lagoon.",
         [("encounters.json", "barrow_lagoon"), ("items.json", "barrow_lagoon")]),
        ("treasure", "Treasure", "On the ridge between Fort Wallace and Bacchus Station, north-east of Fort Wallace: "
         "drop down from the rock path above the rock carving. Three gold bars.",
         [("items.json", "fort_wallace"), ("items.json", "bacchus_station")]),
    ]),
    ("poisonous-trail", "Poisonous Trail", None, [
        ("map-1", "Map 1", "Cairn Lodge at Cairn Lake, in a lockbox under the bed by the door.",
         [("gfh.json", "gfh_cairn_lake"), ("encounters.json", "cairn_lake_1")]),
        ("map-2", "Map 2", "In the base of a hollow tree near Face Rock, Scarlett Meadows, by the road north-west "
         "of Hill Haven Ranch.", [("discoverables.json", "landmark_face_rock")]),
        ("map-3", "Map 3", "Serpent Mound, west of Van Horn: in the centre of the oval rock formation at its western end.",
         [("discoverables.json", "discoverable_serpent_mound")]),
        ("treasure", "Treasure", "Deep in the cave at Elysian Pool, past the campsite and across the chasm. "
         "Four gold bars.", [("bounties.json", "elysian_pool_cave")]),
    ]),
    ("landmarks-of-riches", "Landmarks of Riches", None, [
        ("map-1", "Map 1", "Behind a plaque on the Obelisk north-west of Owanjila, against the western edge of the map.",
         [("discoverables.json", "discoverable_obelisk")]),
        ("map-2", "Map 2", "On the roof of the Tiny Church in Lemoyne.", []),
        ("map-3", "Map 3", "On a window of the Mysterious Hill Home.", []),
        ("map-4", "Map 4", "Inside a tree on a small hill ringed by a trench, near a broken cannon at Bolger Glade.",
         [("bounties.json", "bolger_glade")]),
        ("treasure", "Treasure", "Under a rock at the base of the sundial on Mount Shann, north of Strawberry. "
         "Six gold bars.", [("bounties.json", "mount_shann_mine")]),
    ]),
    ("le-tresor-des-morts", "Le Trésor des Morts", None, [
        ("map-1", "Map", "Pre-order bonus content only. In the unburnt jail cell at Limpany, north of Flatneck Station.",
         []),
        ("riddle-note", "Riddle note", "In the underground passage reached from the Saint Denis docks, in the dirt "
         "wall by a crate.", []),
        ("treasure", "Treasure", "In a tomb in the small mausoleum with a stained-glass window, Saint Denis graveyard. "
         "Six gold bars.", []),
    ]),
    ("elemental-trail", "The Elemental Trail", "ep2", [
        ("map-1", "Map 1", "On a corpse hanging from a cliff on the shore of the Sea of Coronado, south-west of "
         "Tumbleweed. Shoot the rope.", [("items.json", "sea_of_coronado")]),
        ("map-2", "Map 2", "In the chimney at Greenhollow.", [("discoverables.json", "landmark_greenhollow")]),
        ("map-3", "Map 3", "Halfway along the water gutter on stilts near Benedict Point.",
         [("bounties.json", "benedict_point")]),
        ("treasure", "Treasure", "Coot's Chapel cemetery: under a loose rock on the grave with a wooden cross beneath "
         "a tree. Includes the Crow Beak Trinket.", [("discoverables.json", "settlement_coots_chapel")]),
    ]),
    ("mended-map", "Mended Map", None, [
        ("torn-map-1", "Torn map 1", "In a drawer in the hostile Hermit Woman's cabin near the source of Little Creek "
         "River. (Whichever half you find first is called Torn Map 1.)",
         [("discoverables.json", "discoverable_hermit_woman")]),
        ("torn-map-2", "Torn map 2", "In the hostile hermit's house at Manito Glade, Roanoke Ridge.", []),
        ("treasure", "Treasure", "Northern edge of Cholla Springs, west of Twin Rocks. Otis Miller's Revolver.",
         [("bounties.json", "twin_rocks")]),
    ]),
    ("sketched-map", "Sketched Map", None, [
        ("map", "Map", "Stuffed in the chimney of Reed Cottage, north of Annesburg. Kept under Maps, not Treasure Maps.",
         []),
        ("treasure", "Treasure", "From the tree carved with an X on the north-west ridge of Elysian Pool, 20 steps "
         "north and 5 east, under a rock. A gold ingot.", [("bounties.json", "elysian_cave")]),
    ]),
]


def positions(rdomap: Path) -> dict[tuple[str, str], tuple[float, float]]:
    """(file, key) -> first [lat, lng] found for an object carrying that key."""
    found: dict[tuple[str, str], tuple[float, float]] = {}
    wanted = {a for _, _, _, steps in HUNTS for *_, anchors in steps for a in anchors}

    def walk(x, f):
        if isinstance(x, dict):
            lat, lng = x.get("lat", x.get("x")), x.get("lng", x.get("y"))
            if lat is None and isinstance(x.get("locations"), list) and x["locations"]:
                first = x["locations"][0]
                lat, lng = first.get("lat", first.get("x")), first.get("lng", first.get("y"))
            for v in x.values():
                if isinstance(v, str) and (f, v) in wanted and (f, v) not in found and lat is not None:
                    found[(f, v)] = (float(lat), float(lng))
            for v in x.values():
                walk(v, f)
        elif isinstance(x, list):
            for v in x:
                walk(v, f)

    for f in {f for f, _ in wanted}:
        walk(json.loads((rdomap / "data" / f).read_text(encoding="utf-8")), f)
    missing = wanted - found.keys()
    if missing:
        sys.exit(f"RDOMap no longer has: {sorted(missing)}")
    return found


# Save import (docs/research/rdr2-save-format.md): the game records each step of a hunt as a
# found collectable, treasure_hunt_loot_<nn>, numbered through the hunts in order. Its own
# script names each one (RCM_BRIEF_DESC_TH_JACK_01 is loot 01, ..._TH_POISON_01 is loot 09):
# a map step is marked when that map is picked up, the last step when the treasure is.
# Hunt -> the loot number of its first step. The Mended and Sketched maps have none.
TREASURE_LOOT = {"jack-hall-gang": 1, "high-stakes": 5, "poisonous-trail": 9, "le-tresor-des-morts": 13,
                 "elemental-trail": 16, "landmarks-of-riches": 20}


def save_fact(hunt: str, step_index: int) -> str | None:
    """'found:treasure_hunt_loot_09' for the first step of Poisonous Trail, or None."""
    if hunt not in TREASURE_LOOT:
        return None
    return f"found:treasure_hunt_loot_{TREASURE_LOOT[hunt] + step_index:02d}"


def main(rdomap: Path, packs: Path) -> None:
    commit = subprocess.run(["git", "-C", str(rdomap), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    pos = positions(rdomap)
    sections, markers = [], []
    for hid, hname, level, steps in HUNTS:
        page, _ = PAGES[hid]
        items = []
        for i, (sid, sname, clue, anchors) in enumerate(steps):
            item = {"id": f"{hid}-{sid}", "name": f"{hname}: {sname}", "notes": clue}
            if save_fact(hid, i):
                item["save"] = save_fact(hid, i)
            item["links"] = [WIKI + page]
            items.append(item)
            if anchors:
                lat = sum(pos[a][0] for a in anchors) / len(anchors)
                lng = sum(pos[a][1] for a in anchors) / len(anchors)
                markers.append({"id": f"{hid}-{sid}", "name": f"{hname}: {sname}",
                                "pos": [round(lat, 4), round(lng, 4)],
                                "notes": f"Approximate: the area to search. {clue}", "links": [WIKI + page]})
        section = {"id": hid, "name": hname}
        if level:
            section["spoiler"] = level
        section["items"] = items
        sections.append(section)

    revs = ", ".join(f"{p} ({r})" for p, r in PAGES.values())
    out = packs / "rdr2" / "story"
    (out / "checklists").mkdir(parents=True, exist_ok=True)
    (out / "checklists" / "treasure.yaml").write_text(
        "# Generated by tools/import_rdr2_treasure.py. Steps and clues adapted from the Red Dead Wiki,\n"
        "# CC BY-SA (https://www.fandom.com/licensing), pages and revisions:\n"
        f"# {revs}.\n"
        "# This file is shared under the same licence. Re-running the importer overwrites it.\n"
        + yaml.safe_dump({"name": "Treasure hunts", "group": "Collectibles", "order": 30, "markers": "treasure", "sections": sections},
                         sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    (out / "markers").mkdir(parents=True, exist_ok=True)
    (out / "markers" / "treasure.yaml").write_text(
        "# Generated by tools/import_rdr2_treasure.py. Approximate pins: each sits on the place the Red Dead\n"
        "# Wiki names (CC BY-SA), positioned from jeanropke/RDOMap"
        f" (commit {commit or 'unknown'}), Unlicense.\n"
        "# Tick progress in the Treasure hunts checklist. Re-running the importer overwrites this file.\n"
        + yaml.safe_dump(markers, sort_keys=False, allow_unicode=True, width=100, default_flow_style=None),
        encoding="utf-8")
    steps = sum(len(s["items"]) for s in sections)
    print(f"  treasure checklist: {steps} steps in {len(sections)} hunts; {len(markers)} approximate pins")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
