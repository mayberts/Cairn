"""Build the Red Dead Redemption (1) mission checklists from the Red Dead Wiki.

Usage:
    curl -s 'https://reddead.fandom.com/api.php?action=parse&page=Missions_in_Redemption&prop=wikitext|revid&format=json' > /tmp/rdr1-missions.json
    uv run python tools/import_rdr1_missions.py /tmp/rdr1-missions.json packs

Writes:
    packs/rdr1/story/checklists/story.yaml             story missions by part, behind spoiler levels
    packs/rdr1/story/checklists/strangers.yaml         Stranger side missions
    packs/rdr1/undead-nightmare/checklists/missions.yaml

The page lists missions by region and mission giver. Story parts follow the
infobox "previous/next" links on the mission pages: Abigail Marston's first
mission follows Edgar Ross's, and "The Last Enemy That Shall Be Destroyed"
follows Jack Marston's others and is followed only by Strangers. Red Dead Wiki
text is CC BY-SA (https://www.fandom.com/licensing); see docs/research/rdr1-missions.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

WIKI = "https://reddead.fandom.com/wiki/"

# (section id, section name, spoiler level) per mission giver on the page.
STORY_PARTS = {
    "New Austin": ("new-austin", "New Austin", "p1"),
    "Nuevo Paraíso": ("nuevo-paraiso", "Nuevo Paraíso", "p2"),
    "Edgar Ross": ("west-elizabeth", "West Elizabeth", "p3"),
    "Harold MacDougal": ("west-elizabeth", "West Elizabeth", "p3"),
    "Abigail Marston": ("beechers-hope", "Beecher's Hope", "p4"),
    "Jack Marston": ("beechers-hope", "Beecher's Hope", "p4"),
    "Uncle": ("beechers-hope", "Beecher's Hope", "p4"),
}
FINAL = ("The Last Enemy That Shall Be Destroyed", ("finale", "The last mission", "p5"))
NOT_FOR_100 = {"I Know You": "Not needed for 100% completion (per the wiki)."}
# Stranger save facts (docs/research/rdr1-save-format.md): each Stranger is a strand of quest
# slots in the game's quest table (rdr2init), done at state 6 ("quest:<n>"). Linked by the
# strand's last slot, so a Stranger ticks once all its parts are done.
STRANGER_SAVE = {
    "Flowers for a Lady": 3,           # ABANDONED, slots 0-3
    "Aztec Gold": 9,                   # AZTECGOLD, 4-9
    "California": 14,                  # CALIFORNIA, 10-14
    "American Appetites": 20,          # CANNIBAL, 15-20
    "Let No Man Put Asunder": 22,      # CORPSE, 21-22
    "Poppycock": 27,                   # DEALER, 23-27
    "Funny Man": 31,                   # FUNNYMAN, 28-31
    "Who Are You to Judge?": 34,       # HORSELOVE, 32-34
    "Deadalus and Son": 37,            # ICARUS, 35-37
    "I Know You": 42,                  # IKNOWYOU, 38-42
    "Jenny's Faith": 44,               # JENNY, 43-44
    "Eva in Peril": 48,                # KILLERPIMP, 45-48
    "Lights, Camera, Action": 53,      # LIGHTS, 49-53
    "Love is the Opiate": 56,          # OPIATE, 54-56
    "American Lobbyist": 59,           # POLITICIAN, 57-59
    "The Prohibitionist": 63,          # PROHIBIT, 60-63
    "Remember My Family": 67,          # REMEMBER, 64-67
    "Water and Honesty": 71,           # WATER, 68-71
    "The Wronged Woman": 76,           # WRONGED, 72-76
}
# Undead Nightmare save facts (docs/research/rdr1-save-format.md). Its story milestones are
# gDeed records 1-4 ("undead-mission:<n>"); its mission strands are quest slots
# ("undead-quest:<n>", done at state 6) from the game's own quest table in main_z. A strand is
# linked by its last slot, the one the game's story gates wait for, so it never ticks early.
UNDEAD_SAVE = {
    "Love in the Time of Plague": "undead-mission:1",
    "Curious Tales from Blackwater": "undead-quest:5",        # BLACKWATER strand, slots 3-5
    "Get Back in That Hole, Partner": "undead-quest:7",       # SETH, slots 6-7
    "A Cure for Most of What Ails You": "undead-quest:11",    # MERCHANT, slots 8-11
    "American Imperialism": "undead-mission:2",               # story milestone after the strands
    "Mother Superior Blues": "undead-quest:27",               # MOTHER, slots 24-27
    "A Civilized Man": "undead-mission:3",                    # milestone after Mother, Ricketts, MacKenna
    "On a Pale Horse": "undead-mission:4",
    "Birth of the Conservation Movement": "undead-quest:37",  # SASQUATCH, slots 31-37
    "Paternal Pride": "undead-quest:14",                      # BONNIE, slots 12-14
    "Dinner for Two": "undead-quest:18",                      # MARSHAL, slots 15-18
    "Missing Souls": "undead-quest:21",                       # MISSING, slots 19-21
    "Filth and Other Entertainment": "undead-quest:1",        # MACKENNA, slots 0-1
    "Biographies and Lies": "undead-quest:23",                # RICKETTS, slots 22-23
}
LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def link(target: str) -> str:
    return WIKI + quote(target.replace(" ", "_"), safe="_(),'!.")


def item(target: str, display: str | None, notes: str = "") -> dict:
    name = (display or target).strip()
    out = {"id": slug(name), "name": name}
    if notes:
        out["notes"] = notes
    out["links"] = [link(target.strip())]
    return out


def parse(wikitext: str) -> dict[str, list[tuple[str, str, str | None]]]:
    """{heading: [(giver or subheading, target, display), ...]} for each == and === section."""
    sections: dict[str, list] = {}
    heading = sub = None
    for line in wikitext.splitlines():
        if m := re.match(r"^(=+)\s*(.*?)\s*\1\s*$", line):
            heading = re.sub(r"''|\[\[|\]\]", "", m.group(2)).split("|")[-1].strip()
            sections.setdefault(heading, [])
            sub = None
        elif line.startswith(";"):
            sub = re.sub(r"[;\[\]]", "", line).strip()
        elif line.startswith("*") and heading and (m := LINK.search(line)):
            sections[heading].append((sub, m.group(1), m.group(2)))
    return sections


def write(path: Path, revid, body: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Generated by tools/import_rdr1_missions.py from the Red Dead Wiki page\n"
        f"# \"Missions in Redemption\" (revision {revid}), CC BY-SA:\n"
        "# https://reddead.fandom.com/wiki/Missions_in_Redemption\n"
        "# This file is adapted from that page and shared under the same licence (CC BY-SA).\n"
        "# Re-running the importer overwrites this file.\n"
    )
    path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    n = sum(len(s["items"]) for s in body["sections"])
    print(f"  {path}: {n} entries")


def main(src: Path, packs: Path) -> None:
    data = json.loads(src.read_text(encoding="utf-8"))["parse"]
    revid = data.get("revid", "unknown")
    sections = parse(data["wikitext"]["*"])

    story: dict[str, dict] = {}
    for region in ("New Austin", "Nuevo Paraíso", "West Elizabeth"):
        for giver, target, display in sections[region]:
            key = region if region != "West Elizabeth" else giver
            sid, name, level = STORY_PARTS[key]
            if target == FINAL[0]:
                sid, name, level = FINAL[1]
            sec = story.setdefault(sid, {"id": sid, "name": name, "spoiler": level, "items": []})
            sec["items"].append(item(target, display, f"Given by {giver}." if giver else ""))
    order = ["new-austin", "nuevo-paraiso", "west-elizabeth", "beechers-hope", "finale"]
    # The game's save numbers story missions 1-57 in this same order (docs/research/rdr1-save-format.md):
    # its four mission groups end exactly after entries 24, 41, 48 and 57 of this list.
    number = 0
    for sid in order:
        for entry in story[sid]["items"]:
            number += 1
            entry["save"] = f"mission:{number}"
    if number != 57:
        sys.exit(f"expected 57 story missions to number for save import, found {number}")
    write(packs / "rdr1" / "story" / "checklists" / "story.yaml", revid,
          {"name": "Story missions", "group": "Story", "order": 10, "sections": [story[s] for s in order]})

    strangers = [item(t, d, NOT_FOR_100.get((d or t).strip(), "")) for _, t, d in sections["Strangers"]]
    for entry in strangers:
        if entry["name"] in STRANGER_SAVE:
            links = entry.pop("links")
            entry["save"] = f"quest:{STRANGER_SAVE[entry['name']]}"
            entry["links"] = links
    missing = sorted(set(STRANGER_SAVE) - {e["name"] for e in strangers})
    if missing:
        sys.exit(f"STRANGER_SAVE names Strangers the page doesn't list: {', '.join(missing)}")
    write(packs / "rdr1" / "story" / "checklists" / "strangers.yaml", revid,
          {"name": "Strangers", "group": "Side missions", "order": 20,
           "sections": [{"id": "strangers", "name": "Stranger missions", "items": strangers}]})

    un = sections["Undead Nightmare"]
    main_m = [item(t, d) for sub, t, d in un if sub == "Main Missions"]
    side_m = [item(t, d) for sub, t, d in un if sub == "Side Missions"]
    for entry in main_m + side_m:
        if entry["name"] in UNDEAD_SAVE:
            entry["save"] = UNDEAD_SAVE[entry["name"]]
    write(packs / "rdr1" / "undead-nightmare" / "checklists" / "missions.yaml", revid,
          {"name": "Missions", "group": "Story", "order": 10, "sections": [
              {"id": "main", "name": "Main missions", "items": main_m},
              {"id": "side", "name": "Side missions", "items": side_m}]})

    counts = {k: len(v["items"]) for k, v in story.items()}
    print(f"  story parts: {counts}; total {sum(counts.values())}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
