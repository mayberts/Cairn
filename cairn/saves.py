"""Read game save files into "facts" that pack checklist items link to.

A save source works like Steam sync (ADR 0003): it only adds done marks, and
never ticks an item the player has unticked. Which fact means which item lives
in the pack (`save: <fact>` on a checklist item); this module only knows file
formats.

Formats:

rdr1  Red Dead Redemption (PC, 2024) story saves, RDR2SAVE<n>.SAV. See
      docs/research/rdr1-save-format.md. The data is AES-256-ECB encrypted
      with a key built into the game. Cairn does not ship that key: set
      CAIRN_RDR1_SAVE_KEY (64 hex digits). Facts: "mission:<n>" for each
      completed story mission, numbered as in the game (1-57). Undead
      Nightmare saves (RDR2ZOMBIESAVE<n>.SAV) use the same records; nothing
      inside the file tells the two apart, so the file name does, and their
      facts are "undead-mission:<n>".
"""

from __future__ import annotations

import os
import struct
import zlib
from typing import Callable

MAX_SAVE_BYTES = 2 * 1024 * 1024


class SaveError(ValueError):
    """The file is not a save this reader understands, or the key is wrong."""


# ---- rdr1 ----

RDR1_HEADER = 32          # u32 version (1), u32 CRC32 of the rest, u32 size, u32 size, 16 bytes
RDR1_META = b"METAXTR\0"  # at offset 32: save time and title, UTF-16
RDR1_DATA = 1344          # u16 save version at 1336, u16 block type at 1338, u32 block count at 1340
RDR1_ROUNDS = 16          # the data is AES-ECB encrypted 16 times over with the same key
RDR1_DEED_SIZE = 56       # gDeed: u32 count, u32 pad, then count records of 56 bytes
RDR1_DONE = 3             # deed state for "completed"
# Story mission deeds: id = (mission number << 12) | group, one group per part of the story.
RDR1_MISSION_GROUPS = {0x01, 0x11, 0x21, 0x31}


def rdr1_key() -> bytes | None:
    raw = os.environ.get("CAIRN_RDR1_SAVE_KEY", "").strip()
    if not raw:
        return None
    try:
        key = bytes.fromhex(raw)
    except ValueError as e:
        raise SaveError("CAIRN_RDR1_SAVE_KEY must be 64 hex digits") from e
    if len(key) != 32:
        raise SaveError("CAIRN_RDR1_SAVE_KEY must be 64 hex digits (32 bytes)")
    return key


def rdr1_blocks(data: bytes, key: bytes) -> dict[str, bytes]:
    """Decrypt an RDR1 PC save and split it into its named blocks."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    if not (RDR1_DATA < len(data) <= MAX_SAVE_BYTES):
        raise SaveError("not a Red Dead Redemption save (wrong size)")
    version, crc, size1, size2 = struct.unpack_from("<IIII", data, 0)
    if version != 1 or data[32:40] != RDR1_META:
        raise SaveError("not a Red Dead Redemption PC save")
    if size1 != len(data) - RDR1_HEADER or size2 != size1 or zlib.crc32(data[RDR1_HEADER:]) & 0xFFFFFFFF != crc:
        raise SaveError("the save file is damaged or incomplete")
    block_type, count = struct.unpack_from("<HI", data, 1338)
    body = data[RDR1_DATA:]
    if block_type != 0:  # 0 means not encrypted
        whole = len(body) // 16 * 16
        plain = body[:whole]
        decryptor = Cipher(algorithms.AES(key), modes.ECB())
        for _ in range(RDR1_ROUNDS):
            d = decryptor.decryptor()
            plain = d.update(plain) + d.finalize()
        body = plain + body[whole:]
    blocks: dict[str, bytes] = {}
    off = 0
    try:
        for _ in range(count):
            (name_len,) = struct.unpack_from("<I", body, off)
            if not 2 <= name_len <= 64:
                raise SaveError("could not decrypt the save: check CAIRN_RDR1_SAVE_KEY")
            name = body[off + 4:off + 4 + name_len].decode("ascii")
            flag, size = struct.unpack_from("<BI", body, off + 4 + name_len)
            off += 9 + name_len
            if flag != 1 or off + size > len(body):
                raise SaveError("could not decrypt the save: check CAIRN_RDR1_SAVE_KEY")
            blocks[name] = body[off:off + size]
            off += size
    except (struct.error, UnicodeDecodeError) as e:
        raise SaveError("could not decrypt the save: check CAIRN_RDR1_SAVE_KEY") from e
    if off != len(body):
        raise SaveError("could not decrypt the save: check CAIRN_RDR1_SAVE_KEY")
    return blocks


def rdr1_facts(data: bytes, key: bytes, name: str = "") -> set[str]:
    blocks = rdr1_blocks(data, key)
    deeds = blocks.get("gDeed")
    if deeds is None:
        raise SaveError("this save has no story progress (no gDeed block)")
    (count,) = struct.unpack_from("<I", deeds, 0)
    prefix = "undead-mission" if "ZOMBIE" in name.upper() else "mission"
    facts = set()
    for i in range(min(count, (len(deeds) - 8) // RDR1_DEED_SIZE)):
        deed_id, state = struct.unpack_from("<II", deeds, 8 + i * RDR1_DEED_SIZE)
        if state == RDR1_DONE and deed_id & 0xFFF in RDR1_MISSION_GROUPS:
            facts.add(f"{prefix}:{deed_id >> 12}")
    return facts


# ---- registry ----

# format name -> (reads facts from a file, returns the key or None when it is not configured)
# reader(data, key, file name) -> facts
READERS: dict[str, tuple[Callable[[bytes, bytes, str], set[str]], Callable[[], bytes | None]]] = {
    "rdr1": (rdr1_facts, rdr1_key),
}


def available(fmt: str | None) -> bool:
    """True when this server can read saves of this format (the key is configured)."""
    if fmt not in READERS:
        return False
    try:
        return READERS[fmt][1]() is not None
    except SaveError:
        return False


KEY_VARIABLES = {"rdr1": "CAIRN_RDR1_SAVE_KEY"}


def problem(fmt: str | None) -> str | None:
    """Why save import can't run for this format, in words for the player; None when it can."""
    if not fmt:
        return ("This game's game.yaml has no save format. If you keep your own copy of it, "
                "add platforms.save.format (see the README, \"Save files\").")
    if fmt not in READERS:
        return f"Cairn can't read {fmt!r} saves."
    variable = KEY_VARIABLES.get(fmt, "the save key")
    try:
        if READERS[fmt][1]() is None:
            return f"{variable} is not set on the server. Add it to .env and restart Cairn."
    except SaveError as e:
        return f"{e}. Fix it in .env and restart Cairn."
    return None


def describe(facts: set[str], name: str) -> str:
    """'File RDR2SAVE0.SAV: read as a story save with missions 1-6 done.' for error messages."""
    kinds: dict[str, list[int]] = {}
    for fact in facts:
        kind, _, number = fact.rpartition(":")
        if number.isdigit():
            kinds.setdefault(kind, []).append(int(number))
    labels = {"mission": "story mission", "undead-mission": "Undead Nightmare mission"}
    parts = []
    for kind, numbers in sorted(kinds.items()):
        numbers.sort()
        listed = ", ".join(map(str, numbers[:12])) + (" …" if len(numbers) > 12 else "")
        parts.append(f"{labels.get(kind, kind)}s {listed}")
    file = f"File {name!r}" if name else "The browser sent no file name, so this"
    return f"{file} was read as having {' and '.join(parts) or 'nothing'} done."


def import_save(progress, profile: str, mode, data: bytes, name: str = "") -> dict:
    """Mark done every checklist entry whose save fact is in the file. Like Steam sync,
    this only adds marks and skips entries the player has unticked (ADR 0003)."""
    import json
    from datetime import datetime, timezone

    fmt = mode.save_format()
    linked = mode.save_items()
    if not fmt or not linked:
        raise SaveError("this mode has nothing to import from a save")
    facts = read_facts(fmt, data, name)
    keys: set[str] = set()
    hits = 0
    for fact, item in linked.items():
        if fact in facts:
            hits += 1
            keys.add(item.key)
            keys.update(item.implies)
    if facts and not hits:
        # Progress the save shows, none of it for this mode: probably the other mode's save.
        # Say what was found, so a wrong page or a lost file name is easy to spot.
        raise SaveError(f"none of this save's progress belongs on this page. {describe(facts, name)} "
                        f"Is it a save for another mode (for example an Undead Nightmare save, RDR2ZOMBIESAVE…)?")
    added = progress.apply_sync(profile, mode, keys, "save")
    items = mode.checklist_items()
    for k in added:
        if k in items:
            progress.reveal_at_least(profile, mode, items[k].spoiler)
    progress.set_setting(profile, mode, "save_last_import", json.dumps({
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "found": hits, "added": len(added),
    }))
    return {"found": hits, "linked": len(linked), "added": added}


def read_facts(fmt: str, data: bytes, name: str = "") -> set[str]:
    if fmt not in READERS:
        raise SaveError(f"unknown save format {fmt!r}")
    reader, key_for = READERS[fmt]
    key = key_for()
    if key is None:
        raise SaveError("save import is not set up on this server")
    return reader(data, key, name)
