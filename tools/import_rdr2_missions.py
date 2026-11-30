"""Build the RDR2 story mission checklist from the Red Dead Wiki.

Usage:
    curl -s 'https://reddead.fandom.com/api.php?action=parse&page=Missions_in_Redemption_2&prop=wikitext|revid&format=json' > /tmp/missions.json
    uv run python tools/import_rdr2_missions.py /tmp/missions.json packs

Writes packs/rdr2/story/checklists/story.yaml.

The source page is a per-chapter flowchart of mission branches, so a mission
can appear on several branches. Each mission is listed once, in the chapter
and position where the page first names it. Red Dead Wiki text is licensed
CC BY-SA (https://www.fandom.com/licensing); see docs/research/rdr2-missions.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

WIKI = "https://reddead.fandom.com/wiki/"

# Page heading -> (section id, section name, spoiler level id).
CHAPTERS = {
    "Chapter 1: Colter": ("chapter-1", "Chapter 1: Colter", "ch1"),
    "Chapter 2: Horseshoe Overlook": ("chapter-2", "Chapter 2: Horseshoe Overlook", "ch2"),
    "Chapter 3: Clemens Point": ("chapter-3", "Chapter 3: Clemens Point", "ch3"),
    "Chapter 4: Saint Denis": ("chapter-4", "Chapter 4: Saint Denis", "ch4"),
    "Chapter 5: Guarma": ("chapter-5", "Chapter 5: Guarma", "ch5"),
    "Chapter 6: Beaver Hollow": ("chapter-6", "Chapter 6: Beaver Hollow", "ch6"),
    "Epilogue, Part 1: Pronghorn Ranch": ("epilogue-1", "Epilogue Part 1: Pronghorn Ranch", "ep1"),
    "Epilogue, Part 2: Beecher's Hope": ("epilogue-2", "Epilogue Part 2: Beecher's Hope", "ep2"),
}

# Corrections the page itself states outside the flowcharts.
# "That's Murfree Country", "A Fork in the Road" and "Icarus and Friends" are
# listed under Chapter 5 as ways into Chapter 6; the page's trivia counts them
# as Chapter 6 missions and notes Icarus is a Chapter 6 mission on replay.
MOVE_TO = {
    "That's Murfree Country": "chapter-6",
    "A Fork in the Road": "chapter-6",
    "Icarus and Friends": "chapter-6",
}
# Named only in the page's trivia ("including the optional mission ...").
EXTRA = {"chapter-3": [("Money Lending and Other Sins IV", "Money Lending and Other Sins IV", "Optional.")]}
# Listed in Epilogue 2 but described by the page as an optional credits sequence.
SKIP = {"Ending Credits"}
# The page lists these as honor missions (stranger missions counted in the chapters).
HONOR = ("Brothers and Sisters, One and All", "Do Not Seek Absolution", "Help a Brother Out",
         "Money Lending and Other Sins", "Of Men and Angels")
NOTES = {
    # Wording from the page's trivia.
    "Money Lending and Other Sins II": "Three parts (Lily Millet, Wrobel, Chick Matthews) that can be played separately.",
    "Of Men and Angels I": "The wiki describes it as dialogue only.",
}

LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def parse_line(line: str) -> list[tuple[str, str | None, str]]:
    """Missions named on one flowchart line: (name, wiki target or None, note)."""
    body = line.lstrip("#*")
    note = ""
    if "(optional)" in body:
        note = "Optional."
    elif "(cutscene)" in body:
        note = "Cutscene."
    body = re.sub(r"\([^)]*\)", "", body)
    out: list[tuple[str, str | None, str]] = []
    residual = []
    pos = 0
    for m in LINK.finditer(body):
        residual.append(body[pos:m.start()])
        pos = m.end()
        target, display = m.group(1), m.group(2)
        if target.startswith("File:"):
            continue
        out.append(((display or target).strip().strip('"'), target.strip(), note))
    residual.append(body[pos:])
    # Missions named in plain text, e.g. "or We Loved Once and True II".
    for chunk in residual:
        text = re.sub(r"<br\s*/?>|&nbsp;|'''''or'''''|'''|''", " ", chunk)
        text = re.sub(r"^and\s+|\s+and$", "", text.strip()).strip()
        if text not in ("", "and", "or") and re.search(r"[A-Za-z]{3}", text):
            out.append((text.strip(), None, note))
    return out


def build(wikitext: str) -> list[dict]:
    sections = {sid: {"id": sid, "name": name, "spoiler": level, "items": []} for sid, name, level in CHAPTERS.values()}
    seen: set[str] = set()
    current = None
    for raw in wikitext.splitlines():
        heading = re.match(r"^==([^=].*?)==\s*$", raw)
        if heading:
            title = heading.group(1).strip()
            current = CHAPTERS.get(title)
            continue
        if not current or not raw.startswith("#"):
            continue
        for name, target, note in parse_line(raw):
            if name in seen or name in SKIP:
                continue
            seen.add(name)
            sid = MOVE_TO.get(name, current[0])
            item = {"id": slug(name), "name": name}
            notes = [n for n in (note, "Honor mission." if name.startswith(HONOR) else "", NOTES.get(name, "")) if n]
            if notes:
                item["notes"] = " ".join(notes)
            if target:
                item["links"] = [WIKI + quote(target.replace(" ", "_"), safe="_(),'&!.")]
            sections[sid]["items"].append(item)
    for sid, extras in EXTRA.items():
        for name, target, note in extras:
            if name not in seen:
                seen.add(name)
                sections[sid]["items"].append({
                    "id": slug(name), "name": name, "notes": note,
                    "links": [WIKI + quote(target.replace(" ", "_"), safe="_(),'&!.")],
                })
    missing = [s["name"] for s in sections.values() if not s["items"]]
    if missing:
        raise SystemExit(f"no missions found for: {', '.join(missing)} (page layout changed?)")
    return list(sections.values())


def main(src: Path, packs: Path) -> None:
    data = json.loads(src.read_text(encoding="utf-8"))["parse"]
    sections = build(data["wikitext"]["*"])
    revid = data.get("revid", "unknown")
    out = packs / "rdr2" / "story" / "checklists" / "story.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Generated by tools/import_rdr2_missions.py from the Red Dead Wiki page\n"
        f"# \"Missions in Redemption 2\" (revision {revid}), CC BY-SA:\n"
        "# https://reddead.fandom.com/wiki/Missions_in_Redemption_2\n"
        "# This file is adapted from that page and shared under the same licence (CC BY-SA).\n"
        "# Re-running the importer overwrites this file.\n"
    )
    body = {"name": "Story missions", "group": "Story", "order": 10, "sections": sections}
    out.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    for s in sections:
        print(f"  {s['name']}: {len(s['items'])}")
    print(f"  total: {sum(len(s['items']) for s in sections)} -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
