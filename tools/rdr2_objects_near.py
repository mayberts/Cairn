"""List the world objects an RDR2 (PC) save keeps near a map pin, to see why a pin didn't tick.

Usage:
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> python tools/rdr2_objects_near.py SRDR30000 wilderness_chests/chest-15 [metres]

In the Docker image (the key is already set there), copy the save in and run it:
    docker cp SRDR30015 cairn:/tmp/ && docker exec cairn python tools/rdr2_objects_near.py /tmp/SRDR30015 wilderness_chests/chest-15

Prints every object within `metres` (default 25) of the pin: its distance, its model (by name for
the chest models Cairn counts, otherwise by hash) and whether it counts as an opened chest. The
output holds no key and nothing personal, so it's safe to share. Wilderness chests tick from a
strongbox or footlocker the save keeps near the pin (docs/research/rdr2-save-format.md).
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cairn import saves  # noqa: E402
from cairn.packs import load_game  # noqa: E402


def pin_world(lat: float, lng: float) -> tuple[float, float]:
    """Cairn's RDR2 map units to world metres (RDOMap's gameToMap, inverted)."""
    return (lng - 111.29) / 0.01552, (lat + 63.6) / 0.01552


def near(objects, x: float, y: float, metres: float) -> list[tuple[float, int, float, float, float]]:
    found = [(math.hypot(ox - x, oy - y), model, ox, oy, oz) for model, ox, oy, oz in objects]
    return sorted(f for f in found if f[0] <= metres)


def main() -> None:
    args = sys.argv[1:]
    if len(args) not in (2, 3) or "/" not in args[1]:
        sys.exit(__doc__)
    key = saves.rdr2_key()
    if key is None:
        sys.exit("set CAIRN_RDR2_SAVE_KEY to the game's save key (64 hex digits)")
    category, marker_id = args[1].split("/", 1)
    metres = float(args[2]) if len(args) == 3 else 25.0
    packs = Path(os.environ.get("CAIRN_PACKS_DIR") or ROOT / "packs")
    game = load_game(packs / "rdr2")
    marker = game.modes["story"].markers.get(f"marker:{category}/{marker_id}")
    if marker is None:
        sys.exit(f"no story marker {category}/{marker_id}")
    x, y = pin_world(marker.lat, marker.lng)
    names = {saves.joaat(n): n for n in (*saves.RDR2_STRONGBOX_NAMES, "p_firstaidkit01x")}
    hits = near(saves.rdr2_objects(Path(args[0]).read_bytes(), key), x, y, metres)
    print(f"{marker.name} (link {marker.save or 'none'}) at world {x:.1f}, {y:.1f}: "
          f"{len(hits)} objects within {metres:g} m")
    for dist, model, ox, oy, oz in hits:
        label = names.get(model, f"0x{model:08x}")
        counts = ("counts as an opened chest" if model in saves.RDR2_STRONGBOXES else
                  "first aid kit (counts for chest 15 only)" if model in saves.RDR2_KITS else "not a chest model")
        print(f"  {dist:5.1f} m  {label:28}  at {ox:.1f}, {oy:.1f}, {oz:.1f}  {counts}")


if __name__ == "__main__":
    main()
