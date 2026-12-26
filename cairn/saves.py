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
      facts are "undead-mission:<n>". Finished quest slots (gaQuestData,
      state 6) are "quest:<n>", or "undead-quest:<n>" in Undead Nightmare,
      where they hold its mission strands.

stardew  Stardew Valley saves: the main file in Saves/<Name>_<id>/ (plain XML,
      no key). Facts: "fish:<id>" caught, "shipped:<id>" shipped, "museum:<id>" donated, "cooked:<id>"
      dishes cooked, "crafted:<recipe>" recipes crafted at least once, and
      "bundle:<bundle>:<id>" ingredients in Community Center bundles, with
      object ids as in the game data and names compared loosely (stardew_norm).

rdr2  Red Dead Redemption 2 (PC) story saves, SRDR3<nnnn>. See
      docs/research/rdr2-save-format.md. AES-256-ECB with a key built into the
      game; set CAIRN_RDR2_SAVE_KEY. Facts: "mission:<id>" for each mission the
      save lists as complete, where <id> is the game's own mission id (for
      example "wnt1" for Outlaws from the West), and "item:<name>" for each
      item the player carries (cigarette cards: "document_cig_card_gun_8"), and
      "found:<name>" for each collectable the save marks found ("bone_02",
      "rock_04_bgv", "wilderness_chest_12", "orchid_cigar_03"), and
      "flag:<hash>" for each flag the save has set (graves visited), and
      "discovered:<hash>" for each discovered place (dreamcatchers), and
      "opened:<x>,<y>" for each chest the save keeps opened in the world
      (wilderness chests), by its position in RDR2_OPENED_CELL-metre cells.
      The save stores only hashes of the names, so packs write the names and
      FACT_KEYS hashes them for comparison.

skyrim  The Elder Scrolls V: Skyrim saves (.ess; Special Edition, and the older
      Legendary Edition). See docs/research/skyrim-sources.md. No key. Form ids
      are written as the game's 8 hex digits with the official masters at their
      usual load order (00 Skyrim, 01 Update, 02 Dawnguard, 03 HearthFires,
      04 Dragonborn); forms from mods are left out. Facts: "read:<form>" for
      each book the save marks read, "taken:<form>" for each placed reference
      the save shows moved off its spot or removed (an item picked up), and
      "has:<form>" when an inventory (the player's or a container's) holds a
      positive count of that item. "has:" facts are looked up on demand rather
      than listed. "quest:<EDITORID>:<stage>" for each stage of a quest the save
      marks done, with the quest named by its editor id in upper case (as UESP
      gives it): the save stores only form ids, so the reader names quests from
      their stage scripts, which the Creation Kit names QF_<EditorID>_<FormID>
      and the save's script data lists. Any fact may name alternatives,
      "has:a|b": one is enough. An alternative may be a fact of another kind,
      "has:a|read:a" (a book that vanishes once read).
"""

from __future__ import annotations

import os
import re
import struct
import zlib
from typing import Callable

MAX_SAVE_BYTES = 2 * 1024 * 1024
TICKED_KEPT = 1000  # how many newly ticked keys an import remembers for the panel


class SaveError(ValueError):
    """The file is not a save this reader understands, or the key is wrong."""


# ---- rdr1 ----

RDR1_HEADER = 32          # u32 version (1), u32 CRC32 of the rest, u32 size, u32 size, 16 bytes
RDR1_META = b"METAXTR\0"  # at offset 32: save time and title, UTF-16
RDR1_DATA = 1344          # u16 save version at 1336, u16 block type at 1338, u32 block count at 1340
RDR1_ROUNDS = 16          # the data is AES-ECB encrypted 16 times over with the same key
RDR1_DEED_SIZE = 56       # gDeed: u32 count, u32 pad, then count records of 56 bytes
RDR1_DONE = 3             # deed state for "completed"
RDR1_QUEST_SIZE = 48      # gaQuestData: u32 count, u32 pad, then count records of 48 bytes
# gPlayerData holds 16 groups of "social club" bits (u32 count 16 at 260, groups every 8 bytes
# from 268): gang hideouts, bounties, Undead Nightmare cemeteries and towns, among others.
RDR1_BITS_COUNT_AT, RDR1_BITS_AT, RDR1_BITS_STRIDE, RDR1_BIT_GROUPS = 260, 268, 8, 16
RDR1_OUTFIT_SIZE, RDR1_OUTFITS = 72, 31       # gOutfits: u32 31, u32 pad, 31 records; scraps found at +4
RDR1_TREASURE_STAT = 357                      # gRDR2_Stats: treasure hunts done (story), a float
RDR1_AMBIENT_SIZE = 144                       # gAmbientMissions: u32 4, u32 pad, 4 challenge records
# Challenge names at +16 of each record tell the two modes apart; Undead Nightmare's are AMZ*.
RDR1_UNDEAD_CHALLENGES = ("AMZSS", "AMZMH", "AMZFH", "AMZTH")
RDR1_QUEST_DONE = 6       # quest slot state for "completed" (1 is untouched)
# Story mission deeds: id = (mission number << 12) | group, one group per part of the story.
RDR1_MISSION_GROUPS = {0x01, 0x11, 0x21, 0x31}


def rdr1_key() -> bytes | None:
    return _hex_key("CAIRN_RDR1_SAVE_KEY")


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


def rdr1_is_undead(blocks: dict[str, bytes], name: str = "") -> bool:
    """Undead Nightmare save? Its challenge records say so; older guesses went by the file name."""
    ambient = blocks.get("gAmbientMissions", b"")
    names = []
    for i in range(4):
        start = 8 + i * RDR1_AMBIENT_SIZE + 16
        names.append(ambient[start:start + 6].split(b"\0")[0].decode("ascii", "replace"))
    if all(names):
        return tuple(names) == RDR1_UNDEAD_CHALLENGES
    return "ZOMBIE" in name.upper()


def rdr1_facts(data: bytes, key: bytes, name: str = "") -> set[str]:
    blocks = rdr1_blocks(data, key)
    deeds = blocks.get("gDeed")
    if deeds is None:
        raise SaveError("this save has no story progress (no gDeed block)")
    zombie = rdr1_is_undead(blocks, name)
    u = "undead-" if zombie else ""
    facts = set()
    (count,) = struct.unpack_from("<I", deeds, 0)
    for i in range(min(count, (len(deeds) - 8) // RDR1_DEED_SIZE)):
        deed_id, state = struct.unpack_from("<II", deeds, 8 + i * RDR1_DEED_SIZE)
        if state == RDR1_DONE and deed_id & 0xFFF in RDR1_MISSION_GROUPS:
            facts.add(f"{u}mission:{deed_id >> 12}")
    # Quest slots: u32 count, u32 0, then 48-byte records whose first u32 is the state.
    quests = blocks.get("gaQuestData", b"")
    if len(quests) >= 8:
        (count,) = struct.unpack_from("<I", quests, 0)
        for i in range(min(count, (len(quests) - 8) // RDR1_QUEST_SIZE)):
            if struct.unpack_from("<I", quests, 8 + i * RDR1_QUEST_SIZE)[0] == RDR1_QUEST_DONE:
                facts.add(f"{u}quest:{i}")
    # Social club bits ("bit:<group>:<bit>"): the same groups in both modes.
    player = blocks.get("gPlayerData", b"")
    if len(player) >= RDR1_BITS_AT + RDR1_BIT_GROUPS * RDR1_BITS_STRIDE \
            and struct.unpack_from("<I", player, RDR1_BITS_COUNT_AT)[0] == RDR1_BIT_GROUPS:
        for g in range(RDR1_BIT_GROUPS):
            (word,) = struct.unpack_from("<I", player, RDR1_BITS_AT + g * RDR1_BITS_STRIDE)
            facts.update(f"bit:{g}:{b}" for b in range(32) if word >> b & 1)
    # Outfit scraps found ("scrap:<outfit>:<bit>").
    outfits = blocks.get("gOutfits", b"")
    if len(outfits) >= 8 + RDR1_OUTFITS * RDR1_OUTFIT_SIZE and struct.unpack_from("<I", outfits, 0)[0] == RDR1_OUTFITS:
        for o in range(RDR1_OUTFITS):
            (scraps,) = struct.unpack_from("<I", outfits, 8 + o * RDR1_OUTFIT_SIZE + 4)
            facts.update(f"scrap:{o}:{b}" for b in range(32) if scraps >> b & 1)
    # Treasure hunts: done in order, so a rank of n means treasures 1..n.
    rank = 0
    if zombie:
        ambient = blocks.get("gAmbientMissions", b"")
        if len(ambient) >= 8 + 4 * RDR1_AMBIENT_SIZE:
            rank = struct.unpack_from("<I", ambient, 8 + 3 * RDR1_AMBIENT_SIZE + 8)[0]
            rank = 5 if rank == 10 else rank  # 10 is the game's "all done"
    else:
        stats = blocks.get("gRDR2_Stats", b"")
        if len(stats) >= 8 + (RDR1_TREASURE_STAT + 1) * 8:
            value = struct.unpack_from("<f", stats, 8 + RDR1_TREASURE_STAT * 8)[0]
            rank = int(value) if value == value and 0 <= value <= 9 else 0
    facts.update(f"{u}treasure:{n}" for n in range(1, min(rank, 9) + 1))
    return facts


# ---- rdr2 ----

RDR2_HEADER = 0x110        # u32 4, UTF-16LE title such as "(Autosave) American Venom (84.0%) - 07/17/21", padding
RDR2_PARTS = (b"PSIN", b"PMAP", b"PSCH", b"PSIG", b"CHKS")
# Mission states (the game's own enum): 0 incomplete, 1 skipped, 2 complete, 3 bronze, 4 silver, 5 gold.
RDR2_DONE = 2
RDR2_ARRAY = 13            # PSO field type of an array, whose item type is another field of the same struct
RDR2_HASH = 11             # PSO field type of a name hash
RDR2_ENUM = 14


def joaat(text: str) -> int:
    """Jenkins one-at-a-time hash, as Rockstar's games use for names (lower-cased first)."""
    h = 0
    for byte in text.lower().encode():
        h = (h + byte) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


RDR2_MISSIONS = joaat("missions")  # the field holding the mission list
# One item the player carries (struct and field names are hashes; their names aren't known).
RDR2_INVENTORY_ITEM, RDR2_ITEM, RDR2_COUNT = 0x8CE2CF3F, 0xF50C1B43, 0x02B6478E
# Collectable records: a "key" (the collectable's name hash) and one of "found" (bool),
# "state" (enum) or "foundCount". These field names hash case-sensitively.
RDR2_KEY, RDR2_FOUND, RDR2_STATE, RDR2_FOUND_COUNT = 0xE9806307, 0x66593D26, 0x77A848C7, 0xD0D66478
# Flag records: a u32 value and a name hash (field names not known).
RDR2_FLAG_VALUE, RDR2_FLAG_KEY = 0x7F35E4F5, 0x371C022C
RDR2_DISCOVERED = 0x78807D00  # field "Discovered", an array of name hashes
# World objects the game keeps where the player left them (a struct whose fields' names aren't
# known): a position (three floats) and the object's model name hash. Opened chests stay here.
RDR2_OBJECT_POS, RDR2_OBJECT_MODEL = 0x01166164, 0x5FBD29F0
# The models wilderness chests use (the game's own model names): strongboxes and footlockers, and
# the trunks seen holding a chest (p_trunk03x at chest 30, p_trunkvar01x at chest 40). Other trunk
# models are furniture, not counted.
RDR2_STRONGBOX_NAMES = (
    "p_dis_strongboxsm01x", "p_strongbox01x", "p_strongbox01x_open", "p_strongbox_muddy_01x",
    "p_strongbox_rusted_01x", "p_strongbox_snow_01x", "p_strongbox_waterlogged_01x", "p_strongboxsm01x001",
    "p_strongboxsm_muddy_01x", "p_strongboxsm_rusted_01x", "p_strongboxsm_waterlog_01x",
    "p_cs_footlocker01x", "p_footlocker01x", "p_footlocker07x", "p_footlocker07x_loot", "p_footlockeranim01x",
    "s_footlocker01x", "s_footlocker02x", "s_footlocker03x", "s_footlocker04x", "s_footlocker05x",
    "s_footlocker06x", "s_footlockermud02x", "s_footlockersnow03x", "p_trunk03x", "p_trunkvar01x")
# A model hash of 0 (no model name recorded) also counts: in the owner's save of December 2026, chests 35
# and 52, both opened, kept only such an object, 1.6 m and 2.0 m from their pins, and no other pin had
# one within 6 m but chest 83 (1.9 m, beside its strongbox), though 46 of the save's 152 objects have it.
# Model 0xb66b137a (name not known) counts too: the owner's save of December 2026 has only two such objects
# of 150, at chests 4 and 8 (2.3 m and 3.9 m from their pins), both opened.
RDR2_UNNAMED_CHEST_MODELS = (0, 0xB66B137A)
RDR2_STRONGBOXES = {joaat(n) for n in RDR2_STRONGBOX_NAMES} | set(RDR2_UNNAMED_CHEST_MODELS)
# "opened:" facts name a cell of this many metres; each object also names the eight cells around
# its own, so a pack's spot matches an object at least this far away (and at most about 2.8 times it).
RDR2_OPENED_CELL = 5


def rdr2_opened_cell(x: float, y: float) -> str:
    """The "opened:" fact for a world position (metres)."""
    return f"opened:{round(x / RDR2_OPENED_CELL)},{round(y / RDR2_OPENED_CELL)}"


def rdr2_key() -> bytes | None:
    return _hex_key("CAIRN_RDR2_SAVE_KEY")


def _hex_key(variable: str) -> bytes | None:
    raw = os.environ.get(variable, "").strip()
    if not raw:
        return None
    try:
        key = bytes.fromhex(raw)
    except ValueError as e:
        raise SaveError(f"{variable} must be 64 hex digits") from e
    if len(key) != 32:
        raise SaveError(f"{variable} must be 64 hex digits (32 bytes)")
    return key


def rdr2_title(data: bytes) -> str:
    return data[4:RDR2_HEADER].decode("utf-16-le", errors="ignore").split("\x00")[0].strip()


def rdr2_saved_at(data: bytes):
    """When the save was written, from its title ("... - 07/17/21 22:47:38"): the PC's local
    time, month first, as a naive datetime; None when the title has no date."""
    from datetime import datetime

    m = re.search(r"(\d\d)/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d)$", rdr2_title(data))
    if not m:
        return None
    month, day, year, hour, minute, second = map(int, m.groups())
    if month > 12 >= day:  # a day-first title
        month, day = day, month
    try:
        return datetime(2000 + year, month, day, hour, minute, second)
    except ValueError:
        return None


def rdr2_code(data: bytes, key: bytes) -> tuple[bytes, dict[bytes, int]]:
    """Decrypt an RDR2 PC save and find its CODE section: (decrypted bytes, {part tag: offset})."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    if not (RDR2_HEADER < len(data) <= MAX_SAVE_BYTES) or (len(data) - RDR2_HEADER) % 16 \
            or struct.unpack_from(">I", data, 0)[0] != 4:
        raise SaveError("not a Red Dead Redemption 2 PC save")
    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    plain = d.update(data[RDR2_HEADER:]) + d.finalize()
    if plain[:4] != b"RSAV":
        raise SaveError("could not decrypt the save: check CAIRN_RDR2_SAVE_KEY")
    try:
        version, header_size = struct.unpack_from("<II", plain, 4)
        if version != 3 or plain[header_size:header_size + 4] != b"CODE":
            raise SaveError("this Red Dead Redemption 2 save has a layout Cairn doesn't know")
        parts: dict[bytes, int] = {}
        off = header_size + 16
        while plain[off:off + 4] in RDR2_PARTS:
            parts[plain[off:off + 4]] = off
            off += struct.unpack_from(">I", plain, off + 4)[0]
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    if not {b"PSIN", b"PMAP", b"PSCH"} <= parts.keys():
        raise SaveError("the save file is damaged or incomplete")
    return plain, parts


class _Pso:
    """The schema and data blocks of a save's CODE section (Rockstar's PSO format, big-endian)."""

    def __init__(self, data: bytes, key: bytes):
        p, parts = rdr2_code(data, key)
        self.p = p
        psin, pmap, psch = parts[b"PSIN"], parts[b"PMAP"], parts[b"PSCH"]
        try:
            # Schema: struct name hash -> (size, fields), each field (name hash, type, offset, ref).
            self.structs: dict[int, tuple[int, list[tuple[int, int, int, int]]]] = {}
            count, psch_len = struct.unpack_from(">I", p, psch + 8)[0], struct.unpack_from(">I", p, psch + 4)[0]
            index = [struct.unpack_from(">II", p, psch + 12 + k * 8) for k in range(count)]
            ends = sorted({off for _, off in index} | {psch_len})
            for name, off in index:
                word, length = struct.unpack_from(">II", p, psch + off)
                n = word & 0xFFFFFF
                # Enums are stored here too; a struct is a 12-byte head and n 12-byte fields.
                if word >> 24 or ends[ends.index(off) + 1] - off != 12 + n * 12:
                    continue
                fields = []
                for e in range(n):
                    fname, ftype, _sub, foff, ref = struct.unpack_from(">IBBHI", p, psch + off + 12 + e * 12)
                    fields.append((fname, ftype, foff, ref))
                self.structs[name] = (length, fields)
            # Data blocks: (struct name hash, absolute offset, length).
            (nblocks,) = struct.unpack_from(">H", p, pmap + 16)
            self.blocks = []
            for k in range(nblocks):
                name, off, _unk, length = struct.unpack_from(">IIII", p, pmap + 24 + k * 16)
                self.blocks.append((name, psin + off, length))
        except (struct.error, IndexError, ValueError) as e:
            raise SaveError("the save file is damaged or incomplete") from e

    def records(self, struct_hash: int):
        """Every stored instance of a struct: (absolute offset, size)."""
        size = self.structs[struct_hash][0]
        for name, start, length in self.blocks:
            if name == struct_hash:
                for i in range(length // size):
                    yield start + i * size


def rdr2_missions(data: bytes, key: bytes) -> dict[int, int]:
    """{mission name hash: state} from the save's mission list (docs/research/rdr2-save-format.md)."""
    pso = _Pso(data, key)
    p = pso.p
    try:
        # The struct holding the "missions" array, and the struct of one mission.
        for holder, (_, fields) in pso.structs.items():
            array = next((f for f in fields if f[0] == RDR2_MISSIONS and f[1] == RDR2_ARRAY), None)
            if array:
                break
        else:
            raise SaveError("this save has no mission list")
        size, item = pso.structs[fields[array[3]][3]]
        key_at = next(f[2] for f in item if f[1] == RDR2_HASH)
        state_at = next(f[2] for f in item if f[1] == RDR2_ENUM)
        missions: dict[int, int] = {}
        for start in pso.records(holder):
            # The array field is a pointer (block number in the low 12 bits, offset above) and a u16 count.
            ptr, _pad, n = struct.unpack_from(">IIH", p, start + array[2])
            _, base, blen = pso.blocks[(ptr & 0xFFF) - 1]
            base += ptr >> 12
            if (ptr >> 12) + n * size > blen:
                raise SaveError("the save file is damaged or incomplete")
            for i in range(n):
                (h,) = struct.unpack_from(">I", p, base + i * size + key_at)
                (state,) = struct.unpack_from(">I", p, base + i * size + state_at)
                missions[h] = max(state, missions.get(h, 0))
        return missions
    except (struct.error, IndexError, KeyError, StopIteration) as e:
        raise SaveError("the save file is damaged or incomplete") from e


def rdr2_inventory(data: bytes, key: bytes) -> dict[int, int]:
    """{item name hash: count} for what the player is carrying, such as cigarette cards."""
    pso = _Pso(data, key)
    if RDR2_INVENTORY_ITEM not in pso.structs:
        return {}
    try:
        fields = {f[0]: f[2] for f in pso.structs[RDR2_INVENTORY_ITEM][1]}
        item_at, count_at = fields[RDR2_ITEM], fields[RDR2_COUNT]
        items: dict[int, int] = {}
        for start in pso.records(RDR2_INVENTORY_ITEM):
            (h,) = struct.unpack_from(">I", pso.p, start + item_at)
            (n,) = struct.unpack_from(">Q", pso.p, start + count_at)
            if n:
                items[h] = items.get(h, 0) + n
        return items
    except (struct.error, KeyError) as e:
        raise SaveError("the save file is damaged or incomplete") from e


def rdr2_collectables(data: bytes, key: bytes) -> dict[int, int]:
    """{collectable name hash: how far along} for the collectables the save has found: 1 for found,
    2 for found and turned in (dinosaur bones sent to Deborah), or the count for counted ones."""
    pso = _Pso(data, key)
    found: dict[int, int] = {}
    try:
        for name, (_size, fields) in pso.structs.items():
            offsets = {f[0]: (f[1], f[2]) for f in fields}
            if RDR2_KEY not in offsets or not ({RDR2_FOUND, RDR2_STATE, RDR2_FOUND_COUNT} & offsets.keys()):
                continue
            key_at = offsets[RDR2_KEY][1]
            for start in pso.records(name):
                (h,) = struct.unpack_from(">I", pso.p, start + key_at)
                if RDR2_FOUND in offsets:      # a bool
                    value = pso.p[start + offsets[RDR2_FOUND][1]]
                elif RDR2_STATE in offsets:    # an enum: 0 not found, 1 found, 2 turned in
                    (value,) = struct.unpack_from(">I", pso.p, start + offsets[RDR2_STATE][1])
                else:
                    (value,) = struct.unpack_from(">I", pso.p, start + offsets[RDR2_FOUND_COUNT][1])
                if value:
                    found[h] = max(value, found.get(h, 0))
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return found


def rdr2_flags(data: bytes, key: bytes) -> set[int]:
    """Name hashes the save keeps as set flags: a list of (value, name hash) records holding,
    among other things, the graves the player has paid respects at."""
    pso = _Pso(data, key)
    flags: set[int] = set()
    try:
        for name, (_size, fields) in pso.structs.items():
            offsets = {f[0]: f[2] for f in fields}
            if RDR2_FLAG_VALUE not in offsets or RDR2_FLAG_KEY not in offsets:
                continue
            for start in pso.records(name):
                (value,) = struct.unpack_from(">I", pso.p, start + offsets[RDR2_FLAG_VALUE])
                (h,) = struct.unpack_from(">I", pso.p, start + offsets[RDR2_FLAG_KEY])
                if value:
                    flags.add(h)
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return flags


def rdr2_discovered(data: bytes, key: bytes) -> set[int]:
    """Name hashes in the save's list of discovered places (CMapDiscoverables.Discovered):
    landmarks and homesteads, and dreamcatchers once found."""
    pso = _Pso(data, key)
    found: set[int] = set()
    try:
        for name, (_size, fields) in pso.structs.items():
            array = next((f for f in fields if f[0] == RDR2_DISCOVERED and f[1] == RDR2_ARRAY), None)
            if not array:
                continue
            for start in pso.records(name):
                # Pointer: block number in the low 12 bits, byte offset in the top 12; then a u16 count.
                ptr, _pad, n = struct.unpack_from(">IIH", pso.p, start + array[2])
                _, base, blen = pso.blocks[(ptr & 0xFFF) - 1]
                if (ptr >> 20) + 4 * n > blen:
                    raise SaveError("the save file is damaged or incomplete")
                found.update(struct.unpack_from(f">{n}I", pso.p, base + (ptr >> 20)))
    except (struct.error, IndexError) as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return found


# Compendium (docs/research/rdr2-save-format.md): seven lists of {Name hash, flags}, one per
# section. A list is recognised by its flag field; the entry counts when that flag is set.
RDR2_NAME = 0xE6E17F14            # field "Name"
RDR2_COMPENDIUM_FLAGS = {
    0x3D86277B: "discovered",     # animals: this one, not 0x1C495A94 (checked against the menu's count)
    0x1C495A94: "discovered",     # fish, plants, horses
    0xD46AA2A6: "used",           # weapons
    0x4B93008B: "owned",          # equipment (field "owned")
}
# Gangs keep four counters and no flag; a gang counts once any of them is above zero.
RDR2_GANG_COUNTERS = (0x5FC13848, 0x29521227, 0xC31E113A, 0x5EA4FBD2)


# The stats table: records of ({stat hash, subject hash}, s32 value). Per-plant stats count a
# plant as discovered even when its compendium flag is 0 (a picked Blackberry, in one save).
RDR2_STAT_KEY, RDR2_STAT_VALUE = 0xD8D74974, 0xB411FA7E


def _rdr2_stat_subjects(pso: "_Pso") -> set[int]:
    """Subject hashes with any stat above zero."""
    subjects: set[int] = set()
    for name, (_size, fields) in pso.structs.items():
        at = {f[0]: f[2] for f in fields}
        if RDR2_STAT_KEY in at and RDR2_STAT_VALUE in at:
            for start in pso.records(name):
                (subject,) = struct.unpack_from(">I", pso.p, start + at[RDR2_STAT_KEY] + 4)
                (value,) = struct.unpack_from(">i", pso.p, start + at[RDR2_STAT_VALUE])
                if value > 0:
                    subjects.add(subject)
    return subjects


# Names found by hashing guesses against the stat records (owner's save, December 2026): stat names are
# plain upper-case words, and the subjects of KILLS and SHOTS include the ammo types.
RDR2_STAT_NAMES = {joaat(n): n for n in (
    "ANIMAL_KILLS", "CAUGHT", "COLLECTED", "DEATHS", "DISARMS", "EATEN", "FISH_CAUGHT", "HEADSHOTS", "HITS",
    "HITS_PEDS", "KILLS", "POINTS", "RANK", "ROBBED_CASH", "SHOTS", "SKINNED", "TIMES_HOGTIED", "TIMES_LASSOED",
    "USED", "WEAPON_ACCURACY", "WINS", "AMMO_REVOLVER", "AMMO_PISTOL", "AMMO_SHOTGUN", "AMMO_REPEATER",
    "POKER_HAND", "DOMINOES_HAND", "DOMINOES_GAME")}

# Challenge steps the save's stat counters settle: "stat:<name>:<goal>" is true once the stat for that
# subject has reached the goal. Checked against the owner's saves (December 2026): "Win 5 hands of
# poker" completed in the game when WINS for POKER_HAND went from 3 to 5, so it reads the lifetime counter.
RDR2_STAT_GOALS = {"poker_hand_wins": ("WINS", "POKER_HAND", (5,))}


# The nine sets of single-player challenges: how many steps of each the player has completed. One
# record per set (struct "CSaveChallengeLinear"): the set's name hash and its "rank". The steps of a
# set are done in order, so rank n means steps 1 to n. Checked against the game's menu (December
# 2026): rank 5 for Master Hunter with step 5 complete and 6 half done, 1 for Bandit with 2 half done.
RDR2_CHALLENGE, RDR2_CHALLENGE_NAME, RDR2_CHALLENGE_RANK = 0xCC37DA5C, 0xE6E17F14, 0xE118B47E
# Our name for each set (its section in the challenges checklist) -> the game's.
RDR2_CHALLENGE_SETS = {
    "bandit": "sp_chal_band_root", "explorer": "sp_chal_expl_root", "gambler": "sp_chal_gamb_root",
    "herbalist": "sp_chal_herb_root", "horseman": "sp_chal_horse_root", "master-hunter": "sp_chal_hunt_root",
    "sharpshooter": "sp_chal_shot_root", "survivalist": "sp_chal_surv_root", "weapons-expert": "sp_chal_weap_root",
}
RDR2_CHALLENGE_STEPS = 10


def rdr2_challenges(data: bytes, key: bytes) -> set[str]:
    """"challenge:<set>:<step>" for each challenge step the player has completed."""
    pso = _Pso(data, key)
    if RDR2_CHALLENGE not in pso.structs:
        return set()
    at = {f[0]: f[2] for f in pso.structs[RDR2_CHALLENGE][1]}
    if RDR2_CHALLENGE_NAME not in at or RDR2_CHALLENGE_RANK not in at:
        return set()
    sets = {joaat(game): name for name, game in RDR2_CHALLENGE_SETS.items()}
    facts: set[str] = set()
    try:
        for start in pso.records(RDR2_CHALLENGE):
            (h,) = struct.unpack_from(">I", pso.p, start + at[RDR2_CHALLENGE_NAME])
            (rank,) = struct.unpack_from(">I", pso.p, start + at[RDR2_CHALLENGE_RANK])
            if h in sets and rank <= RDR2_CHALLENGE_STEPS:
                facts |= {f"challenge:{sets[h]}:{n}" for n in range(1, rank + 1)}
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return facts


def rdr2_stats(data: bytes, key: bytes) -> list[tuple[int, int, int, float]]:
    """Every stat record in the save: (stat name hash, subject hash, value as an s32, the same four
    bytes as a float). Unmapped; tools/rdr2_stats_dump.py prints them to work out which is which."""
    pso = _Pso(data, key)
    out = []
    try:
        for name, (_size, fields) in pso.structs.items():
            at = {f[0]: f[2] for f in fields}
            if RDR2_STAT_KEY in at and RDR2_STAT_VALUE in at:
                for start in pso.records(name):
                    stat, subject = struct.unpack_from(">II", pso.p, start + at[RDR2_STAT_KEY])
                    (value,) = struct.unpack_from(">i", pso.p, start + at[RDR2_STAT_VALUE])
                    (as_float,) = struct.unpack_from(">f", pso.p, start + at[RDR2_STAT_VALUE])
                    out.append((stat, subject, value, as_float))
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return out


def rdr2_struct_records(data: bytes, key: bytes) -> dict[int, tuple[list[tuple[int, int, int, int]], list[bytes]]]:
    """{struct name hash: (fields, the raw bytes of each stored record)} for every struct the save has
    data blocks of. Fields are (name hash, type, offset, ref) as the schema lists them. For
    tools/rdr2_save_diff.py, which compares two saves to find where a game event is recorded."""
    pso = _Pso(data, key)
    out = {}
    try:
        for name, (size, fields) in pso.structs.items():
            if size <= 0:
                continue
            records = [bytes(pso.p[start:start + size]) for start in pso.records(name)]
            if records:
                out[name] = (sorted(fields, key=lambda f: f[2]), records)
    except (struct.error, IndexError) as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return out


def rdr2_objects(data: bytes, key: bytes) -> list[tuple[int, float, float, float]]:
    """(model name hash, x, y, z in world metres) for each world object the save keeps."""
    pso = _Pso(data, key)
    out = []
    try:
        for name, (_size, fields) in pso.structs.items():
            at = {f[0]: f[2] for f in fields}
            if RDR2_OBJECT_POS not in at or RDR2_OBJECT_MODEL not in at:
                continue
            for start in pso.records(name):
                (model,) = struct.unpack_from(">I", pso.p, start + at[RDR2_OBJECT_MODEL])
                x, y, z = struct.unpack_from(">fff", pso.p, start + at[RDR2_OBJECT_POS])
                if abs(x) < 1e5 and abs(y) < 1e5:
                    out.append((model, x, y, z))
    except struct.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return out


def rdr2_opened(data: bytes, key: bytes) -> set[str]:
    """"opened:" facts for the chest models among the world objects the save keeps (opened chests)."""
    facts: set[str] = set()
    for model, x, y, _z in rdr2_objects(data, key):
        if model in RDR2_STRONGBOXES:
            cx, cy = round(x / RDR2_OPENED_CELL), round(y / RDR2_OPENED_CELL)
            facts |= {f"opened:{cx + dx},{cy + dy}" for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    return facts


def rdr2_compendium(data: bytes, key: bytes) -> set[int]:
    """Name hashes (the entries' own text labels) of the compendium entries the save counts.
    Checked against the game's own menu counts (docs/research/rdr2-save-format.md)."""
    pso = _Pso(data, key)
    found: set[int] = set()
    try:
        stats = _rdr2_stat_subjects(pso)
        for name, (_size, fields) in pso.structs.items():
            if not fields or fields[0][0] != RDR2_NAME:
                continue
            # The list's flag; animals have two and the first in RDR2_COMPENDIUM_FLAGS wins.
            flags = [at for flag in RDR2_COMPENDIUM_FLAGS for f0, ftype, at, _r in fields
                     if f0 == flag and ftype in (0, 2)][:1]
            # Plants: just a name and the flag. Their stats count too.
            plants = len(fields) == 2 and fields[1][0] == 0x1C495A94
            counters = [f[2] for f in fields if f[0] in RDR2_GANG_COUNTERS and f[1] == 6]
            if not flags and len(counters) != len(RDR2_GANG_COUNTERS):
                continue
            for start in pso.records(name):
                (h,) = struct.unpack_from(">I", pso.p, start + fields[0][2])
                if flags and (pso.p[start + flags[0]] or (plants and h in stats)):
                    found.add(h)
                elif not flags and any(struct.unpack_from(">I", pso.p, start + c)[0] for c in counters):
                    found.add(h)
    except (struct.error, IndexError) as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return found


def rdr2_stat_goals(data: bytes, key: bytes) -> set[str]:
    """"stat:<name>:<goal>" for each goal in RDR2_STAT_GOALS that the save's stat counters have reached."""
    values = {(stat, subject): value for stat, subject, value, _ in rdr2_stats(data, key)}
    facts = set()
    for name, (stat, subject, goals) in RDR2_STAT_GOALS.items():
        value = values.get((joaat(stat), joaat(subject)), 0)
        facts |= {f"stat:{name}:{goal}" for goal in goals if value >= goal}
    return facts


def rdr2_facts(data: bytes, key: bytes, name: str = "") -> set[str]:
    facts = {f"mission:0x{h:08x}" for h, state in rdr2_missions(data, key).items() if state >= RDR2_DONE}
    facts |= {f"item:0x{h:08x}" for h in rdr2_inventory(data, key)}
    facts |= {f"found:0x{h:08x}" for h in rdr2_collectables(data, key)}
    facts |= {f"flag:0x{h:08x}" for h in rdr2_flags(data, key)}
    facts |= {f"compendium:0x{h:08x}" for h in rdr2_compendium(data, key)}
    facts |= rdr2_opened(data, key)
    facts |= rdr2_stat_goals(data, key)
    facts |= rdr2_challenges(data, key)
    return facts | {f"discovered:0x{h:08x}" for h in rdr2_discovered(data, key)}


def rdr2_fact_key(fact: str) -> str:
    """Packs name missions, items and collectables by the game's own names ("mission:wnt1",
    "item:document_cig_card_gun_8", "found:bone_02"), or by hash ("found:0x91377ff2") where
    the name isn't known; the save stores only hashes."""
    kind, _, name = fact.partition(":")
    if re.fullmatch(r"0x[0-9a-f]{8}", name) or kind in ("opened", "stat", "challenge"):  # a hash whose name isn't known, a place, a stat goal, a challenge step
        return fact
    return f"{kind}:0x{joaat(name):08x}"


# ---- stardew ----

STARDEW_MAX_BYTES = 50 * 1024 * 1024  # late-game saves run to tens of megabytes
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


# fact kind -> what describe() calls one of them
STARDEW_KINDS = {"fish": "kinds of fish caught", "shipped": "kinds of items shipped", "museum": "museum donations", "cooked": "dishes cooked",
                 "crafted": "recipes crafted", "bundle": "bundle ingredients"}


def stardew_norm(name: str) -> str:
    """Bundle and recipe names compared loosely: 'Blacksmith's' = 'Blacksmiths', '2,500g' = 'g2500'."""
    n = re.sub(r"[^a-z0-9]", "", name.lower())
    if re.fullmatch(r"\d+g", n):
        n = "g" + n[:-1]
    return n


def stardew_id(text: str | None) -> str:
    """'(O)128' or '128' -> '128' (object ids; 1.6 qualifies them with a type)."""
    return re.sub(r"^\([A-Za-z]+\)", "", (text or "").strip())


def stardew_key(item) -> str | None:
    """The key of a serialized dictionary entry: <item><key><string|int>...</></key>...</item>."""
    key = item.find("key")
    if key is None or not len(key):
        return None
    return key[0].text


def stardew_facts(data: bytes, key: bytes, name: str = "") -> set[str]:
    import xml.etree.ElementTree as ET

    head = data[:4096]
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise SaveError("not a Stardew Valley save (it declares XML entities)")
    if b"<SaveGame" not in head:
        if b"<Farmer" in head:
            raise SaveError("that's the SaveGameInfo file: pick the other file in the save folder, "
                            "the one named like the folder (Name_123456789)")
        raise SaveError("not a Stardew Valley save")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise SaveError("the save file is damaged or incomplete") from e
    player = root.find("player")
    if player is None:
        raise SaveError("this save has no player")
    facts: set[str] = set()
    for item in player.findall("fishCaught/item"):
        if (k := stardew_key(item)) is not None:
            facts.add(f"fish:{stardew_id(k)}")
    for item in player.findall("basicShipped/item"):  # the Collections tab's Items Shipped
        k, value = stardew_key(item), item.find("value")
        if k is not None and value is not None and len(value) and (value[0].text or "0").strip() not in ("0", ""):
            facts.add(f"shipped:{stardew_id(k)}")
    for item in player.findall("recipesCooked/item"):
        if (k := stardew_key(item)) is not None:
            facts.add(f"cooked:{stardew_id(k)}")
    for item in player.findall("craftingRecipes/item"):
        k, value = stardew_key(item), item.find("value")
        if k and value is not None and len(value) and (value[0].text or "0").strip() not in ("0", ""):
            facts.add(f"crafted:{stardew_norm(k)}")
    locations = root.findall("locations/GameLocation")
    for loc in locations:
        if loc.get(XSI_TYPE) == "LibraryMuseum":
            for item in loc.findall("museumPieces/item"):
                value = item.find("value")
                if value is not None and len(value):
                    facts.add(f"museum:{stardew_id(value[0].text)}")
    # Bundles: bundleData names each bundle ("Pantry/0" -> "Spring Crops/<reward>/<id count quality ...>/...");
    # the Community Center's bundles say which of its ingredients are in.
    names: dict[str, tuple[str, list[str]]] = {}
    for item in root.findall("bundleData/item"):
        k, value = stardew_key(item), item.find("value")
        if not k or "/" not in k or value is None or not len(value):
            continue
        fields = (value[0].text or "").split("/")
        if len(fields) < 3:
            continue
        parts = fields[2].split()
        names[k.split("/", 1)[1]] = (stardew_norm(fields[0]), [stardew_id(p) for p in parts[0::3]])
    for loc in locations:
        if loc.get(XSI_TYPE) != "CommunityCenter":
            continue
        for item in loc.findall("bundles/item"):
            index, value = stardew_key(item), item.find("value")
            if index not in names or value is None or not len(value):
                continue
            bundle, ingredients = names[index]
            for i, flag in enumerate(value[0]):
                if (flag.text or "").strip() == "true" and i < len(ingredients):
                    # a bundle can ask for the same item twice (Construction: Wood, Wood): the second is "<id>#2"
                    n = ingredients[:i].count(ingredients[i])
                    facts.add(f"bundle:{bundle}:{ingredients[i]}" + (f"#{n + 1}" if n else ""))
    return facts


# ---- skyrim ----

SKYRIM_MAGIC = b"TESV_SAVEGAME"
SKYRIM_MAX_BYTES = 64 * 1024 * 1024        # late saves with many mods run to tens of megabytes
SKYRIM_MAX_BODY = 512 * 1024 * 1024        # what a compressed body may claim to unpack to
# The official masters keep these load order slots, so their forms have fixed ids.
SKYRIM_MASTERS = {"skyrim.esm": 0x00, "update.esm": 0x01, "dawnguard.esm": 0x02,
                  "hearthfires.esm": 0x03, "dragonborn.esm": 0x04}
# Change form types (the low 6 bits of the type byte) and the flags read here.
SKYRIM_REFR, SKYRIM_ACHR, SKYRIM_QUEST, SKYRIM_BOOK = 0, 1, 8, 13
SKYRIM_QUEST_STAGES = 0x80000000           # CHANGE_QUEST_STAGES
# A quest's stage script, named by the Creation Kit: QF_<editor id>_<form id as authored>.
SKYRIM_QUEST_SCRIPT = re.compile(rb"QF_([A-Za-z0-9_]+)_([0-9A-Fa-f]{8})(?![0-9A-Za-z_])")
SKYRIM_BOOK_READ = 0x40 | 0x20             # CHANGE_BOOK_READ, CHANGE_BOOK_TEACHES (a skill book used up)
SKYRIM_FORM_FLAGS, SKYRIM_CELL_CHANGED = 0x01, 0x08   # deleted or disabled; moved into another cell or a container
SKYRIM_INVENTORY = 0x20 | 0x08000000       # CHANGE_REFR_INVENTORY, CHANGE_REFR_LEVELED_INVENTORY


class _Reader:
    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise SaveError("the save file is damaged or incomplete")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.take(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def wstring(self) -> str:
        return self.take(self.u16()).decode("utf-8", errors="replace")


class SkyrimSave:
    """The parts of a Skyrim save Cairn reads: plugins, the form id table and the change forms."""

    def __init__(self, data: bytes):
        if not data.startswith(SKYRIM_MAGIC):
            raise SaveError("not a Skyrim save (.ess)")
        r = _Reader(data, len(SKYRIM_MAGIC))
        header_size = r.u32()
        start = r.pos
        self.version = r.u32()
        r.u32()  # save number
        self.player = r.wstring()
        self.level = r.u32()
        self.location = r.wstring()
        r.wstring(); r.wstring(); r.u16(); r.take(8); r.take(8)  # game date, race, sex, xp, file time
        width, height = r.u32(), r.u32()
        compression = r.u16() if self.version >= 12 else 0
        r.pos = start + header_size
        r.take((4 if self.version >= 12 else 3) * width * height)  # the screenshot
        if self.version >= 12:
            size, packed = r.u32(), r.u32()
            body = r.take(packed) if compression else data[r.pos:]
            if compression == 2:
                import lz4.block

                if size > SKYRIM_MAX_BODY:
                    raise SaveError("the save file is damaged (it claims an impossible size)")
                try:
                    body = lz4.block.decompress(body, uncompressed_size=size)
                except Exception as e:  # lz4 raises LZ4BlockError
                    raise SaveError("the save file is damaged or incomplete") from e
            elif compression == 1:
                try:
                    body = zlib.decompress(body)
                except zlib.error as e:
                    raise SaveError("the save file is damaged or incomplete") from e
            elif compression:
                raise SaveError(f"this save uses compression {compression}, which Cairn can't read")
        else:
            body = data[r.pos:]
        self._parse_body(body)

    def _parse_body(self, body: bytes) -> None:
        self.body = body
        r = _Reader(body)
        form_version = r.u8()
        info_size = r.u32()
        info_start = r.pos
        self.plugins = [r.wstring() for _ in range(r.u8())]
        after_plugins = r.pos
        self.light_plugins: list[str] = []
        candidates = [info_start + info_size]
        if form_version >= 78:  # Special Edition saves list light (ESL) plugins too
            self.light_plugins = [r.wstring() for _ in range(r.u16())]
            candidates.append(r.pos)
        candidates.append(after_plugins)
        # The file location table: 6 offsets, 3 table counts, the change form count, 15 unused.
        for at in candidates:
            t = _Reader(body, at)
            try:
                offsets = [t.u32() for _ in range(6)]
                counts = [t.u32() for _ in range(4)]
                t.take(60)
                first_type = _Reader(body, t.pos).u32()
            except SaveError:
                continue
            if first_type == 0 and counts[0] < 64 and counts[1] < 64:
                break
        else:
            raise SaveError("the save file is damaged or in a layout Cairn doesn't know")
        table1 = t.pos
        delta = offsets[2] - table1  # the offsets count from a point before the body
        self.forms: list[int] = []
        ids = _Reader(body, offsets[0] - delta)
        try:
            count = ids.u32()
            self.forms = list(struct.unpack(f"<{count}I", ids.take(4 * count)))
        except (SaveError, struct.error) as e:
            raise SaveError("the save file is damaged or incomplete") from e
        # Change forms: refID, flags, type, version, two lengths sized by the type's top bits, data.
        self.changes: list[tuple[int, int, int, bytes]] = []  # (refID, flags, type, data)
        c = _Reader(body, offsets[4] - delta)
        for _ in range(counts[3]):
            ref = int.from_bytes(c.take(3), "big")
            flags = c.u32()
            kind = c.u8()
            c.u8()  # version
            width = kind >> 6
            if width == 0:
                length, raw = c.u8(), c.u8()
            elif width == 1:
                length, raw = c.u16(), c.u16()
            else:
                length, raw = c.u32(), c.u32()
            self.changes.append((ref, flags, kind & 0x3F, c.take(length) if raw == 0 else _inflate(c.take(length), raw)))

    def form_id(self, ref: int) -> int | None:
        """A save RefID as the game's form id (official masters at their usual slots), or None
        for nothing, a form made during play, or a mod's form."""
        kind, value = ref >> 22, ref & 0x3FFFFF
        if kind == 1:
            return value  # Skyrim.esm
        if kind != 0 or value == 0 or value > len(self.forms):
            return None
        form = self.forms[value - 1]
        slot = form >> 24
        if slot >= len(self.plugins):
            return None
        master = SKYRIM_MASTERS.get(self.plugins[slot].lower())
        return None if master is None else (master << 24) | (form & 0xFFFFFF)

    def refs_for(self, form: int) -> set[bytes]:
        """The ways a form id can appear as a RefID in this save."""
        out = set()
        if form >> 24 == 0 and form <= 0x3FFFFF:
            out.add((0x400000 | form).to_bytes(3, "big"))
        slot = next((i for i, p in enumerate(self.plugins)
                     if SKYRIM_MASTERS.get(p.lower()) == form >> 24), None)
        if slot is not None:
            want = (slot << 24) | (form & 0xFFFFFF)
            out.update((i + 1).to_bytes(3, "big") for i, f in enumerate(self.forms) if f == want and i + 1 <= 0x3FFFFF)
        return out


def _inflate(data: bytes, size: int) -> bytes:
    """A change form's zlib data, unpacked to the size the form gives."""
    try:
        out = zlib.decompressobj().decompress(data, size)
    except zlib.error as e:
        raise SaveError("the save file is damaged or incomplete") from e
    return out


def skyrim_inventory_count(blob: bytes, ref: bytes) -> int:
    """The largest positive count after this RefID in an inventory change form, or 0.

    An inventory entry is the item's RefID, a signed 32-bit count and its extra data. The
    data before the inventory (extra data) isn't fully documented, so rather than walk it,
    this looks for the item's RefID followed by a plausible count."""
    best, at = 0, blob.find(ref)
    while at != -1:
        if at + 7 <= len(blob):
            n = struct.unpack_from("<i", blob, at + 3)[0]
            if 0 < n <= 1_000_000:
                best = max(best, n)
        at = blob.find(ref, at + 1)
    return best


class SkyrimFacts(set):
    """Facts from a Skyrim save. "has:<form>" is answered on demand from the inventories,
    and any fact may list alternatives separated by "|"."""

    def __init__(self, save: SkyrimSave, facts: set[str]):
        super().__init__(facts)
        self.save = save
        self._inventories = [d for ref, flags, kind, d in save.changes
                             if kind in (SKYRIM_REFR, SKYRIM_ACHR) and flags & SKYRIM_INVENTORY]

    def has(self, form: int) -> bool:
        refs = self.save.refs_for(form)
        return any(skyrim_inventory_count(d, ref) for d in self._inventories for ref in refs)

    def __contains__(self, fact: object) -> bool:
        if not isinstance(fact, str):
            return False
        for one in skyrim_alternatives(fact):
            if set.__contains__(self, one):
                return True
            kind, _, form = one.partition(":")
            if kind == "has" and re.fullmatch(r"[0-9A-Fa-f]{8}", form) and self.has(int(form, 16)):
                return True
        return False


def _vsval(r: _Reader) -> int:
    """Skyrim's variable-size count: the low 2 bits of the first byte say 1, 2 or 3 bytes."""
    first = r.u8()
    size = first & 3
    if size == 0:
        return first >> 2
    if size == 1:
        return (first | r.u8() << 8) >> 2
    return (first | r.u8() << 8 | r.u8() << 16) >> 2


def skyrim_quest_stages(data: bytes, flags: int) -> list[tuple[int, int]]:
    """A QUST change form's stages: [(stage, status)], status non-zero when done."""
    if not flags & SKYRIM_QUEST_STAGES:
        return []
    r = _Reader(data)
    r.take((6 if flags & 0x01 else 0) + (2 if flags & 0x02 else 0) + (4 if flags & 0x04 else 0))
    out = []
    for _ in range(_vsval(r)):
        stage = struct.unpack("<h", r.take(2))[0]
        out.append((stage, r.u8()))
    return out


def skyrim_quest_names(save: SkyrimSave) -> dict[int, str]:
    """{quest form id: editor id in upper case}, from the stage script names the save lists,
    for the quests the save has change forms for."""
    quests = set()
    for ref, flags, kind, _ in save.changes:
        if kind == SKYRIM_QUEST and (form := save.form_id(ref)) is not None:
            quests.add(form)
    by_low: dict[int, list[int]] = {}
    for form in quests:
        by_low.setdefault(form & 0xFFFFFF, []).append(form)
    names: dict[int, str] = {}
    for m in SKYRIM_QUEST_SCRIPT.finditer(save.body):
        editor, authored = m.group(1).decode().upper(), int(m.group(2), 16)
        forms = by_low.get(authored & 0xFFFFFF, [])
        # The id is as its own file numbers it (Dragonborn's own quests say 02, not 04), so
        # match on the low 24 bits; where two masters share them, take the exact one.
        form = authored if authored in forms else forms[0] if len(forms) == 1 else None
        if form is not None:
            names.setdefault(form, editor)
    return names


def skyrim_facts(data: bytes, key: bytes, name: str = "") -> set[str]:
    save = SkyrimSave(data)
    facts: set[str] = set()
    names = skyrim_quest_names(save)
    for ref, flags, kind, blob in save.changes:
        if kind == SKYRIM_QUEST and (editor := names.get(save.form_id(ref))):
            try:
                stages = skyrim_quest_stages(blob, flags)
            except SaveError:
                continue  # a form laid out in a way the notes don't cover: skip it, not the save
            facts.update(f"quest:{editor}:{stage}" for stage, status in stages if status)
    for ref, flags, kind, _ in save.changes:
        if kind == SKYRIM_BOOK and flags & SKYRIM_BOOK_READ:
            prefix = "read"
        elif kind == SKYRIM_REFR and flags & (SKYRIM_FORM_FLAGS | SKYRIM_CELL_CHANGED):
            prefix = "taken"
        else:
            continue
        form = save.form_id(ref)
        if form is not None:
            facts.add(f"{prefix}:{form:08X}")
    return SkyrimFacts(save, facts)


SKYRIM_FACT_KINDS = ("read", "taken", "has", "quest")


def skyrim_alternatives(fact: str) -> list[str]:
    """"has:a|b|read:c" -> ["has:a", "has:b", "read:c"]: an alternative is a fact of the kind
    before it unless it names its own (a quest's "MQ101:20" names a quest, not a kind)."""
    kind, _, rest = fact.partition(":")
    out = []
    for alt in rest.split("|"):
        own, sep, value = alt.partition(":")
        if sep and own.lower() in SKYRIM_FACT_KINDS:
            kind, alt = own.lower(), value
        out.append(f"{kind}:{alt}")
    return out


def skyrim_fact_key(fact: str) -> str:
    """Packs may write form ids and editor ids in any case: compare in upper case."""
    if not fact.partition(":")[2]:
        return fact
    out, last = [], None
    for one in skyrim_alternatives(fact):
        kind, _, value = one.partition(":")
        out.append(value.upper() if kind == last else f"{kind}:{value.upper()}")
        last = kind
    return "|".join(out)


# ---- registry ----

# format name -> (reads facts from a file, returns the key or None when it is not configured)
# reader(data, key, file name) -> facts
READERS: dict[str, tuple[Callable[[bytes, bytes, str], set[str]], Callable[[], bytes | None]]] = {
    "rdr1": (rdr1_facts, rdr1_key),
    "rdr2": (rdr2_facts, rdr2_key),
    "stardew": (stardew_facts, lambda: b""),  # plain XML: no key needed
    "skyrim": (skyrim_facts, lambda: b""),    # no key needed
}
# Largest upload each format accepts.
MAX_BYTES = {"stardew": STARDEW_MAX_BYTES, "skyrim": SKYRIM_MAX_BYTES}


def max_bytes(fmt: str | None) -> int:
    return MAX_BYTES.get(fmt or "", MAX_SAVE_BYTES)
# Formats whose files say when they were saved: data -> naive local datetime or None.
SAVED_AT: dict[str, Callable[[bytes], object]] = {"rdr2": rdr2_saved_at}
# How a pack's save: value is turned into what the reader produces, where the two differ.
FACT_KEYS: dict[str, Callable[[str], str]] = {"rdr2": rdr2_fact_key, "skyrim": skyrim_fact_key}


def available(fmt: str | None) -> bool:
    """True when this server can read saves of this format (the key is configured)."""
    if fmt not in READERS:
        return False
    try:
        return READERS[fmt][1]() is not None
    except SaveError:
        return False


KEY_VARIABLES = {"rdr1": "CAIRN_RDR1_SAVE_KEY", "rdr2": "CAIRN_RDR2_SAVE_KEY"}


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


# fact kind -> how describe() counts them, (one, many)
PHRASES = {"read": ("book read", "books read"), "taken": ("placed object moved or taken", "placed objects moved or taken"),
           "quest": ("quest stage done", "quest stages done")}


def describe(facts: set[str], name: str) -> str:
    """'File RDR2SAVE0.SAV: read as a story save with missions 1-6 done.' for error messages."""
    kinds: dict[str, list[int]] = {}
    hashed: dict[str, int] = {}
    for fact in facts:
        kind, _, number = fact.rpartition(":")
        if fact.startswith("stat:"):  # a challenge goal the save's counters have reached
            hashed["stat"] = hashed.get("stat", 0) + 1
        elif fact.startswith("challenge:"):
            hashed["challenge"] = hashed.get("challenge", 0) + 1
        elif fact.split(":", 1)[0] in STARDEW_KINDS or fact.split(":", 1)[0] in PHRASES:  # counted, not listed
            kind = fact.split(":", 1)[0]
            hashed[kind] = hashed.get(kind, 0) + 1
        elif number.isdigit():
            kinds.setdefault(kind, []).append(int(number))
        else:
            hashed[kind] = hashed.get(kind, 0) + 1
    labels = {"mission": "story mission", "undead-mission": "Undead Nightmare mission",
              "quest": "quest slot", "undead-quest": "Undead Nightmare quest slot",
              "treasure": "treasure hunt", "undead-treasure": "Undead Nightmare treasure hunt",
              "bit": "progress flag", "scrap": "outfit scrap"}
    parts = []
    for kind, numbers in sorted(kinds.items()):
        numbers.sort()
        listed = ", ".join(map(str, numbers[:12])) + (" …" if len(numbers) > 12 else "")
        parts.append(f"{labels.get(kind, kind)}s {listed}")
    for kind, n in sorted(hashed.items()):
        if kind == "opened":  # each opened chest names nine cells, so a count would mislead
            continue
        if kind in STARDEW_KINDS:
            parts.append(f"{STARDEW_KINDS[kind]}: {n}")
            continue
        if kind in PHRASES:
            parts.append(f"{n} {PHRASES[kind][n != 1]}")
            continue
        label = {"item": "carried item", "found": "collectable", "discovered": "discovered place",
                 "compendium": "compendium entry", "stat": "challenge goal reached",
                 "challenge": "challenge step"}.get(kind, kind)
        plural = label[:-1] + "ies" if label.endswith("y") else label + "s"
        parts.append(f"{n} {label if n == 1 else plural}")
    file = f"File {name!r}" if name else "The browser sent no file name, so this"
    return f"{file} was read as having {' and '.join(parts) or 'nothing'} done."


def import_save(progress, profile: str, mode, data: bytes, name: str = "", tz_offset: int | None = None) -> dict:
    """Mark done every checklist entry whose save fact is in the file. Like Steam sync,
    this only adds marks and skips entries the player has unticked (ADR 0003).

    Where the save says when it was written, its entries are dated then (they were done
    by that time); tz_offset is the browser's getTimezoneOffset(), minutes behind UTC."""
    import json
    from datetime import datetime, timedelta, timezone

    fmt = mode.save_format()
    linked = mode.save_links()
    if not fmt or not linked:
        raise SaveError("this mode has nothing to import from a save")
    facts = read_facts(fmt, data, name)
    keys: set[str] = set()
    hits = 0
    to_key = FACT_KEYS.get(fmt, str)
    for fact, holders in linked.items():
        if to_key(fact) in facts:
            hits += 1
            for item in holders:
                keys.add(item.key)
                keys.update(item.implies)
    if facts and not hits:
        # Progress the save shows, none of it for this mode: probably the other mode's save.
        # Say what was found, so a wrong page or a lost file name is easy to spot.
        raise SaveError(f"none of this save's progress belongs on this page. {describe(facts, name)} "
                        f"Is it a save for another mode (for example an Undead Nightmare save, RDR2ZOMBIESAVE…)?")
    when: dict[str, str] = {}
    saved = SAVED_AT[fmt](data) if fmt in SAVED_AT else None
    if saved is not None:
        utc = saved + timedelta(minutes=tz_offset if tz_offset is not None and abs(tz_offset) <= 14 * 60 else 0)
        if utc <= datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1):  # not a clock gone wrong
            when = dict.fromkeys(keys, utc.strftime("%Y-%m-%dT%H:%M:%SZ"))
    added = progress.apply_sync(profile, mode, keys, "save", when)
    items = mode.checklist_items()
    for k in added:
        if k in items:
            progress.reveal_at_least(profile, mode, items[k].spoiler)
    progress.set_setting(profile, mode, "save_last_import", json.dumps({
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "found": hits, "added": len(added),
        "ticked": added[:TICKED_KEPT],  # so the panel can list them after a reload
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
