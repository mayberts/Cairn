"""Check CAIRN_RDR2_SAVE_KEY against your own Red Dead Redemption 2 (PC) save.

Usage:
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> uv run python tools/check_rdr2_save_key.py SRDR30000 [--all]

Prints the save's title and the linked story missions and collectables it shows,
or why it could not be read. --all also lists the save's other finished
missions (Strangers and so on) and carried items by hash, which helps when
mapping more of the save (docs/research/rdr2-save-format.md). The key is
never printed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cairn import saves  # noqa: E402
from cairn.packs import load_game  # noqa: E402


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    data = Path(args[0]).read_bytes()
    try:
        key = saves.rdr2_key()
        if key is None:
            sys.exit("CAIRN_RDR2_SAVE_KEY is not set")
        facts = saves.rdr2_facts(data, key)
    except saves.SaveError as e:
        sys.exit(f"Not OK: {e}")
    print(f"OK: the key reads this save ({saves.rdr2_title(data) or 'no title'}).")
    # The packs the server uses (in the Docker image, /data/packs), else this checkout's.
    packs = Path(os.environ.get("CAIRN_PACKS_DIR") or ROOT / "packs")
    linked = load_game(packs / "rdr2").modes["story"].save_items()
    names = {saves.rdr2_fact_key(fact): item.name for fact, item in linked.items()}
    done = [names[f] for f in sorted(facts) if f in names]
    print(f"Linked entries done (story missions and map markers): {len(done)} of {len(linked)} linked")
    for name in sorted(done):
        print(f"  {name}")
    other = sorted(f for f in facts if f not in names)
    print(f"Other missions and carried items in the save: {len(other)}")
    if "--all" in sys.argv:
        for fact in other:
            print(f"  {fact}")


if __name__ == "__main__":
    main()
