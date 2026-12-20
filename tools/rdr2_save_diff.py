"""Compare two RDR2 (PC) saves record by record, to find where the game stores an event.

Usage:
    CAIRN_RDR2_SAVE_KEY=<64 hex digits> python tools/rdr2_save_diff.py BEFORE AFTER [--all] [--max N]

In the Docker image (the key is already set there), copy the saves in first:
    docker cp before/SRDR30002 cairn:/tmp/before && docker cp after/SRDR30006 cairn:/tmp/after
    docker exec cairn python tools/rdr2_save_diff.py /tmp/before /tmp/after

Save, do one thing in the game (win a poker hand, say), save again, then compare. The save is a set
of tables of fixed-size records; for each table this prints the records only the BEFORE save has
("-") and only the AFTER save has ("+"), each as the words at the table's field offsets, so a record
that changed shows as one "-" line and one "+" line. Tables whose records differ in more than --max
places (default 12) are only counted, since that is noise such as timers and the world's objects.
The stat table and the world objects are left out unless --all, as tools/rdr2_stats_dump.py and
tools/rdr2_objects_near.py cover them. The output has hashes and numbers only, no key and nothing
personal, so it is safe to share.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cairn import saves  # noqa: E402

MAX_FIELDS = 14  # fields shown per record


def covered(fields) -> bool:
    """True for the stat table and the world objects, which have their own tools."""
    names = {f[0] for f in fields}
    return {saves.RDR2_STAT_KEY, saves.RDR2_STAT_VALUE} <= names or {saves.RDR2_OBJECT_POS, saves.RDR2_OBJECT_MODEL} <= names


def show(record: bytes, fields) -> str:
    """The record's words at its fields' offsets: name hash at offset = word (as a hash, and as an
    integer too when small)."""
    parts = []
    for fname, _ftype, off, _ref in fields[:MAX_FIELDS]:
        if off + 4 > len(record):
            continue
        word = int.from_bytes(record[off:off + 4], "big")
        small = f" ({word})" if 0 < word < 100000 else ""
        parts.append(f"{saves.RDR2_STAT_NAMES.get(fname, f'{fname:08x}')}@{off}=0x{word:08x}{small}")
    if len(fields) > MAX_FIELDS:
        parts.append(f"... {len(fields) - MAX_FIELDS} more fields")
    return "  ".join(parts)


def diff(before: dict, after: dict, every: bool = False, limit: int = 12) -> list[str]:
    lines = []
    for struct_hash in sorted(set(before) | set(after)):
        fields = (after.get(struct_hash) or before.get(struct_hash))[0]
        if not every and covered(fields):
            continue
        old = Counter(before.get(struct_hash, (None, []))[1])
        new = Counter(after.get(struct_hash, (None, []))[1])
        removed, added = old - new, new - old
        n = sum(removed.values()) + sum(added.values())
        if not n:
            continue
        head = f"table 0x{struct_hash:08x}: {sum(old.values())} -> {sum(new.values())} records"
        if n > limit:
            lines.append(f"{head}; {n} differ, not listed (more than --max {limit})")
            continue
        lines.append(head)
        lines += [f"  - {show(r, fields)}" for r in removed.elements()]
        lines += [f"  + {show(r, fields)}" for r in added.elements()]
    return lines


def main() -> None:
    args = sys.argv[1:]
    every = "--all" in args
    limit = 12
    if "--max" in args:
        i = args.index("--max")
        try:
            limit = int(args[i + 1])
        except (IndexError, ValueError):
            sys.exit(__doc__)
        del args[i:i + 2]
    args = [a for a in args if a != "--all"]
    if len(args) != 2:
        sys.exit(__doc__)
    key = saves.rdr2_key()
    if key is None:
        sys.exit("set CAIRN_RDR2_SAVE_KEY to the game's save key (64 hex digits)")
    before, after = (saves.rdr2_struct_records(Path(a).read_bytes(), key) for a in args)
    lines = diff(before, after, every, limit)
    print(f"{len([x for x in lines if x.startswith('table')])} tables differ:")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
