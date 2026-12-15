"""Print the stat records an RDR2 (PC) save keeps, to work out which stat is which challenge counter.

Usage:
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> python tools/rdr2_stats_dump.py SRDR30000
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> python tools/rdr2_stats_dump.py BEFORE AFTER

In the Docker image (the key is already set there), copy the saves in first:
    docker cp SRDR30015 cairn:/tmp/ && docker exec cairn python tools/rdr2_stats_dump.py /tmp/SRDR30015

With one save it prints every record whose value isn't zero: stat hash, subject hash, the value as an
integer and, in brackets, the same four bytes as a float (some stats are fractions, such as distances
or seconds). With two saves it prints only the records that changed, which is how to find a counter:
save, do one thing in the game (hold up a townsperson, say), save again, and compare. The output holds
hashes and numbers only, no key and nothing personal, so it's safe to share.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cairn import saves  # noqa: E402


def load(path: str, key: bytes) -> dict[tuple[int, int], tuple[int, float]]:
    return {(stat, subject): (value, as_float)
            for stat, subject, value, as_float in saves.rdr2_stats(Path(path).read_bytes(), key)}


def label(h: int) -> str:
    """0x<hash>, with the name where one is known."""
    name = saves.RDR2_STAT_NAMES.get(h)
    return f"0x{h:08x}" + (f" {name}" if name else "")


def show(stat: int, subject: int, value: int, as_float: float, before: int | None = None) -> str:
    was = "" if before is None else f"  was {before}"
    return f"  stat {label(stat)}  subject {label(subject)}  {value:>12}  [{as_float:.4g}]{was}"


def main() -> None:
    paths = sys.argv[1:]
    if len(paths) not in (1, 2):
        sys.exit(__doc__)
    key = saves.rdr2_key()
    if key is None:
        sys.exit("set CAIRN_RDR2_SAVE_KEY to the game's save key (64 hex digits)")
    after = load(paths[-1], key)
    if len(paths) == 1:
        rows = sorted((k, v) for k, v in after.items() if v[0] or v[1])
        print(f"{len(rows)} stat records that aren't zero (of {len(after)}):")
        for (stat, subject), (value, as_float) in rows:
            print(show(stat, subject, value, as_float))
        return
    before = load(paths[0], key)
    changed = [(k, after.get(k, (0, 0.0)), before.get(k, (0, 0.0))) for k in sorted(set(before) | set(after))
               if before.get(k) != after.get(k)]
    print(f"{len(changed)} stat records changed (of {len(after)}):")
    for (stat, subject), (value, as_float), (was, _) in changed:
        print(show(stat, subject, value, as_float, was))


if __name__ == "__main__":
    main()
