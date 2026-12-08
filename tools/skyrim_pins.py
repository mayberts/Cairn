"""Write approximate map pins for the Skyrim Dragon Priest masks and Stones of Barenziah.

Usage:
    uv run python tools/skyrim_pins.py packs

No open source gives Skyrim's place coordinates: UESP keeps them in its map database, which isn't
open to scripts, and the wiki pages carry none. And the map, Bart's drawing, isn't to scale. So
each place below was placed by hand in the map's units (its SVG's, 7413 x 5245, y down): a pin
inside a city sits on the city's crest, a little apart from its neighbours, and a dungeon sits
where UESP's place page puts it ("Northeast of Whiterun / Southwest of Irkngthand"), judged
against the cities and rivers the map draws. They are approximate, like RDR2's treasure pins:
good for "roughly here", not to the step.

The Dragonborn masks are on Solstheim, which Bart's map doesn't show. They go on the pack's own
Solstheim sketch (tools/skyrim_map/solstheim.py), at the places that tool draws.

Writes packs/skyrim/main/markers/{dragon_priest_masks,stones_of_barenziah}.yaml. Each pin's id is
its checklist entry's, so ticking one ticks the other.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import yaml

_spec = importlib.util.spec_from_file_location("solstheim", Path(__file__).parent / "skyrim_map" / "solstheim.py")
solstheim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(solstheim)

# Map units (x right, y down) of the places used, judged by hand; see the docstring.
CITY = {
    "Solitude": (2394, 784), "Dawnstar": (4184, 847), "Winterhold": (5551, 874),
    "Morthal": (2924, 1562), "Windhelm": (5922, 1986), "Whiterun": (4015, 2728),
    "Markarth": (519, 2585), "Falkreath": (3061, 4237), "Riften": (6716, 4343),
}
PLACE = {
    # Dragon Priest masks
    "Valthume": (1330, 2760),            # The Reach: southeast of Markarth
    "Labyrinthian": (3200, 1960),        # Hjaalmarch: southeast of Morthal
    "Bromjunaar Sanctuary": (3290, 1900),  # above Labyrinthian
    "Shearpoint": (4720, 2260),          # The Pale: northeast of Whiterun
    "Skuldafn": (6900, 2700),            # Eastmarch: the Velothi Mountains
    "Ragnvald": (660, 1900),             # The Reach: north of Markarth
    "Forelhost": (6950, 4600),           # The Rift: southeast of Riften
    "High Gate Ruins": (3640, 760),      # The Pale: west of Dawnstar, on the coast
    "Volskygge": (1250, 760),            # Haafingar: west of Solitude
    # Stones of Barenziah outside the cities
    "Dead Crone Rock": (640, 3060),      # The Reach: south-southwest of Markarth
    "Black-Briar Lodge": (6960, 4250),   # The Rift: east of Riften
    "Ansilvund": (6760, 3560),           # Eastmarch: north of Riften
    "Stony Creek Cave": (6500, 3000),    # Eastmarch: southeast of Windhelm
    "Rannveig's Fast": (2700, 2350),     # Whiterun Hold: east-northeast of Rorikstead
    "Fellglow Keep": (4500, 2500),       # Whiterun Hold: east-northeast of Whiterun
    "Sunderstone Gorge": (2950, 3850),   # Falkreath Hold: north-northwest of Falkreath
    "Yngvild": (4650, 760),              # Winterhold: east-northeast of Dawnstar
    "Hob's Fall Cave": (5150, 850),      # Winterhold: west of Winterhold
    "Reeking Cave": (2150, 600),         # Haafingar: northwest of Solitude
    "Dainty Sload": (2450, 650),         # Haafingar: off Solitude's docks
    "Pinewatch": (3450, 4150),           # Falkreath Hold: northeast of Falkreath
    "Dark Brotherhood Sanctuary": (2650, 4280),  # Falkreath Hold: west of Falkreath
}

# Checklist entry -> where it is: a PLACE, or (city, nth pin in that city).
MASKS = {
    "hevnoraak": "Valthume", "konahrik": "Bromjunaar Sanctuary", "krosis": "Shearpoint",
    "morokei": "Labyrinthian", "nahkriin": "Skuldafn", "otar": "Ragnvald", "rahgot": "Forelhost",
    "vokun": "High Gate Ruins", "volsung": "Volskygge", "wooden-mask": ("Labyrinthian", 1),
}
# Dragonborn masks, on the Solstheim map: checklist entry -> a place solstheim.py draws.
SOLSTHEIM_MASKS = {
    "ahzidal": "Kolbjorn Barrow",      # in the barrow
    "dukaan": "White Ridge Barrow",    # White Ridge Sanctum, inside the barrow
    "miraak": "Temple of Miraak",      # Miraak's temple, where the Dragonborn quest leads
    "zahkriisos": "Raven Rock",        # Raven Rock Mine, in the town
}
STONES = {
    "hall-of-the-dead": ("Whiterun", 0), "dragonsreach": ("Whiterun", 1), "jorrvaskr": ("Whiterun", 2),
    "blue-palace": ("Solitude", 0), "proudspire-manor": ("Solitude", 1), "mistveil-keep": ("Riften", 0),
    "palace-of-the-kings-upstairs": ("Windhelm", 0), "house-of-clan-shatter-shield": ("Windhelm", 1),
    "the-treasury-house": ("Markarth", 0), "understone-keep": ("Markarth", 1),
    "arch-mages-quarters": ("Winterhold", 0),
    "dead-crone-rock": "Dead Crone Rock", "black-briar-lodge": "Black-Briar Lodge", "ansilvund": "Ansilvund",
    "stony-creek-cave": "Stony Creek Cave", "rannveigs-fast": "Rannveig's Fast", "fellglow-keep": "Fellglow Keep",
    "dainty-sload": "Dainty Sload", "sunderstone-gorge": "Sunderstone Gorge", "yngvild": "Yngvild",
    "hobs-fall-cave": "Hob's Fall Cave", "reeking-cave": "Reeking Cave", "pinewatch-bandits-sanctuary": "Pinewatch",
    "dark-brotherhood-sanctuary": "Dark Brotherhood Sanctuary",
}
# Pins sharing a place fan out around it, so each can be clicked.
SPREAD = [(0, 0), (90, 60), (-90, 60), (0, 110)]


def where(spec, places: dict | None = None) -> tuple[float, float]:
    if places is not None:
        return places[spec]
    if isinstance(spec, tuple):
        name, n = spec
        x, y = CITY.get(name) or PLACE[name]
        dx, dy = SPREAD[n]
        return x + dx, y + dy
    return PLACE[spec]


def pins(checklist: Path, placed: dict, map_id: str | None = None, places: dict | None = None) -> list[dict]:
    data = yaml.safe_load(checklist.read_text(encoding="utf-8"))
    items = {i["id"]: i for s in data["sections"] for i in s["items"]}
    unknown = set(placed) - set(items)
    if unknown:
        raise SystemExit(f"{checklist.name}: no entries {sorted(unknown)}")
    out = []
    for item_id, spec in placed.items():
        x, y = where(spec, places)
        item = items[item_id]
        pin = {"id": item_id, "name": item["name"]}
        if map_id:
            pin["map"] = map_id
        pin["pos"] = [-float(y), float(x)]
        if item.get("notes"):
            pin["notes"] = item["notes"]
        if item.get("links"):
            pin["links"] = item["links"]
        out.append(pin)
    return out


HEADER = ("# Generated by tools/skyrim_pins.py: approximate positions placed by hand on Bart's map and the\n"
          "# Solstheim sketch (see the tool); notes and links from the checklist, adapted from UESP\n"
          "# (CC BY-SA 2.5). Re-running the tool overwrites this file.\n")


def main(argv: list[str]) -> None:
    if len(argv) != 1:
        raise SystemExit(__doc__)
    mode = Path(argv[0]) / "skyrim" / "main"
    for cat, checklist, placed in [("dragon_priest_masks", "dragon-priest-masks", MASKS),
                                   ("stones_of_barenziah", "stones-of-barenziah", STONES)]:
        out = pins(mode / "checklists" / f"{checklist}.yaml", placed)
        if cat == "dragon_priest_masks":
            out += pins(mode / "checklists" / f"{checklist}.yaml", SOLSTHEIM_MASKS, "solstheim", solstheim.PLACES)
        path = mode / "markers" / f"{cat}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        print(f"wrote {len(out)} pins to {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
