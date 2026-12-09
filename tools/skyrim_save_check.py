"""Show what a Skyrim save says about each linked checklist entry, to see why one did or didn't tick.

Usage:
    python tools/skyrim_save_check.py "Save 12 - Dovahkiin  Whiterun  01.23.45.ess" [all]

In the Docker image, copy the save in and run it:
    docker cp "Save 12.ess" cairn:/tmp/s.ess && docker exec cairn python tools/skyrim_save_check.py /tmp/s.ess

For every Dragon Priest mask and Stone of Barenziah, prints whether it ticks and what the save
holds for it: for a stone, the change form of the placed gem (its change flags); for a mask, each
inventory holding it (the holder's form id and the count). Then how many skill books and quests
tick, and how many quests the save could name (from their stage scripts). With `all`, every skill
book and quest is listed too, a quest with the stages the save has done. The output holds form
ids, counts and the game's own quest ids, no names from the save, so it's safe to share.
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
    args = sys.argv[1:]
    if len(args) not in (1, 2) or (len(args) == 2 and args[1] != "all"):
        sys.exit(__doc__)
    facts = saves.read_facts("skyrim", Path(args[0]).read_bytes(), Path(args[0]).name)
    save = facts.save
    by_ref = {}
    for ref, flags, kind, data in save.changes:
        by_ref.setdefault(ref, []).append((flags, kind, data))
    print(f"Save format version {save.version}, {len(save.plugins)} plugins, {len(save.light_plugins)} light plugins, "
          f"{len(save.changes)} change forms, {len(save.forms)} form ids")
    packs = Path(os.environ.get("CAIRN_PACKS_DIR") or ROOT / "packs")
    mode = load_game(packs / "skyrim").modes["main"]
    items = [i for i in mode.checklist_items().values() if i.save]
    books = [i for i in items if i.save.startswith("read:")]
    quests = [i for i in items if i.save.startswith("quest:")]
    for item in items:
        if item in books or item in quests:
            continue
        kind, _, forms = saves.skyrim_fact_key(item.save).partition(":")
        ticks = f"{kind}:{forms}" in facts
        print(f"{item.name} ({item.save}): {'ticks' if ticks else 'does not tick'}")
        for form in forms.split("|"):
            for ref in sorted(save.refs_for(int(form, 16))):
                if kind == "taken":
                    for flags, k, _ in by_ref.get(int.from_bytes(ref, "big"), []):
                        print(f"    change form type {k}, flags 0x{flags:08x}")
                if kind == "has":
                    for holder, flags, k, data in save.changes:
                        if k in (saves.SKYRIM_REFR, saves.SKYRIM_ACHR) and flags & saves.SKYRIM_INVENTORY:
                            n = saves.skyrim_inventory_count(data, ref)
                            if n:
                                who = save.form_id(holder)
                                name = "the player" if who == 0x14 else f"{who:08X}" if who is not None else "a mod's or new form"
                                print(f"    {form}: {n} in {name}")
    read = [i for i in books if saves.skyrim_fact_key(i.save) in facts]
    print(f"Skill books: {len(read)} of {len(books)} tick")
    if len(args) == 2:
        for item in books:
            print(f"    {'read' if item in read else '    '}  {item.name} ({item.save})")
    names = saves.skyrim_quest_names(save)
    quest_forms = sum(1 for _, _, kind, _ in save.changes if kind == saves.SKYRIM_QUEST)
    done = [i for i in quests if saves.skyrim_fact_key(i.save) in facts]
    print(f"Quests: {len(done)} of {len(quests)} tick ({quest_forms} quest change forms, "
          f"{len(names)} quest scripts named)")
    if len(args) == 2:
        stages: dict[str, list[str]] = {}
        for fact in facts:
            if fact.startswith("quest:"):
                editor, _, stage = fact[6:].partition(":")
                stages.setdefault(editor, []).append(stage)
        for item in quests:
            editor = saves.skyrim_fact_key(item.save)[6:].split(":")[0]
            have = ", ".join(sorted(stages.get(editor, []), key=int)) or "none"
            print(f"    {'done' if item in done else '    '}  {item.name} ({item.save}; stages done: {have})")


if __name__ == "__main__":
    main()
