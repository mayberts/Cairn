"""Check CAIRN_RDR1_SAVE_KEY against your own Red Dead Redemption (PC) save.

Usage:
    CAIRN_RDR1_SAVE_KEY=<64 hex digits> uv run python tools/check_rdr1_save_key.py RDR2SAVE0.SAV [--blocks]

Prints the save's title and the story missions it shows as done, or why it
could not be read. --blocks also lists the save's named data blocks and sizes,
which helps when mapping more of the save (docs/research/rdr1-save-format.md).
The key is never printed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cairn import saves  # noqa: E402


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    data = Path(args[0]).read_bytes()
    try:
        key = saves.rdr1_key()
        if key is None:
            sys.exit("CAIRN_RDR1_SAVE_KEY is not set")
        blocks = saves.rdr1_blocks(data, key)
        facts = saves.rdr1_facts(data, key, Path(args[0]).name)
    except saves.SaveError as e:
        sys.exit(f"Not OK: {e}")
    meta = data[56:400].decode("utf-16-le", errors="ignore").split("\x00")[0].strip()
    kind = "Undead Nightmare missions" if any(f.startswith("undead-") for f in facts) else "Story missions"
    missions = sorted(int(f.rsplit(":", 1)[1]) for f in facts)
    print(f"OK: the key reads this save ({meta or 'no title'}).")
    print(f"{kind} done: {len(missions)} {missions}")
    if "--blocks" in sys.argv:
        for name, block in blocks.items():
            print(f"  {name:30} {len(block):6} bytes")


if __name__ == "__main__":
    main()
