"""Build the Red Dead Redemption challenge checklists from the Red Dead Wiki.

Usage:
    W='https://reddead.fandom.com/api.php?action=parse&prop=wikitext|revid&format=json&page='
    curl -s "${W}Single-player_Challenges_in_Redemption" > /tmp/rdr1-challenges.json
    curl -s "${W}Undead_Nightmare_Challenges" > /tmp/rdr1-undead-challenges.json
    curl -s "${W}Undead_Treasure_Hunter" > /tmp/rdr1-undead-treasure.json
    uv run python tools/import_rdr1_challenges.py /tmp/rdr1-challenges.json \\
        /tmp/rdr1-undead-challenges.json /tmp/rdr1-undead-treasure.json packs

Writes packs/rdr1/story/checklists/challenges.yaml (Sharpshooter, Survivalist, Master
Hunter and Treasure Hunter, ten ranks each) and packs/rdr1/undead-nightmare/checklists/
challenges.yaml (Undead Hunter, Undead Treasure Hunter, Undead Sharpshooter and Four Horses
of the Apocalypse, five ranks each). The DLC weapon-mastery sets are left out.

Treasure Hunter ranks tick from a save: the save counts the treasures found, in order
(cairn/saves.py, `treasure:<n>` and `undead-treasure:<n>`). The rest are ticked by hand.
Red Dead Wiki text is licensed CC BY-SA (https://www.fandom.com/licensing); see
docs/research/rdr1-challenges.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

WIKI = "https://reddead.fandom.com/wiki/"
BASE_SETS = ("Sharpshooter", "Survivalist", "Master Hunter", "Treasure Hunter")
UNDEAD_SETS = ("Undead Hunter", "Undead Treasure Hunter", "Undead Sharpshooter", "Four Horses of the Apocalypse")


def clean(text: str) -> str:
    """Wiki markup to plain text: links to their label, no bold, refs, files or templates."""
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text)
    text = re.sub(r"\{\{[^}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:file|image):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"<br\s*/?>", ", ", text)
    text = text.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", text).strip()


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def page(path: Path) -> tuple[str, int]:
    p = json.loads(path.read_text())["parse"]
    return p["wikitext"]["*"], p["revid"]


def base_sets(wikitext: str) -> dict[str, list[str]]:
    """{set name: [rank 1 text, ..., rank 10 text]} from the base game's rank tables."""
    out = {}
    parts = re.split(r"^==='''(.+?)'''===\s*$", wikitext, flags=re.M)
    for name, body in zip(parts[1::2], parts[2::2]):
        if name not in BASE_SETS:
            continue
        rows = re.findall(r"^\|'''Rank (\d+)'''\s*\n\|(.*)$", body, flags=re.M)
        ranks = [clean(text) for n, text in rows]
        if [int(n) for n, _ in rows] != list(range(1, 11)):
            raise SystemExit(f"{name}: expected ranks 1-10, got {[n for n, _ in rows]}")
        out[name] = ranks
    if list(out) != list(BASE_SETS):
        raise SystemExit(f"found sets {list(out)}, expected {list(BASE_SETS)}")
    return out


def undead_bullets(wikitext: str, heading: str) -> list[str]:
    """'*Rank N: text' bullets under ==heading== on the Undead Nightmare challenges page."""
    m = re.search(rf"^=={re.escape(heading)}==\s*$(.*?)(?=^==[^=])", wikitext, flags=re.M | re.S)
    if not m:
        raise SystemExit(f"no section {heading!r}")
    return [clean(t) for t in re.findall(r"^\*\s*Ranks? [\d -]+:\s*(.*)$", m.group(1), flags=re.M)]


def undead_treasure(wikitext: str) -> list[str]:
    """Where each Undead Treasure Hunter treasure is: the first paragraph under ===Rank N===."""
    out = []
    for n in range(1, 6):
        m = re.search(rf"^===Rank {n}===\s*$(.*?)(?=^==)", wikitext, flags=re.M | re.S)
        if not m:
            raise SystemExit(f"Undead Treasure Hunter: no rank {n}")
        paras = [clean(p) for p in re.split(r"\n\s*\n", m.group(1))]
        out.append(next(p for p in paras if p and not p.startswith("<gallery")))
    return out


def item(set_name: str, n: int, name: str, **extra) -> dict:
    return {"id": f"{slug(set_name)}-{n}", "name": f"{n}. {name}", **extra}


def story_sections(sets: dict[str, list[str]]) -> list[dict]:
    sections = []
    for name, ranks in sets.items():
        link = [WIKI + f"{name.replace(' ', '_')}_Challenges"]
        if name == "Treasure Hunter":
            # Ranks 1-9 are the nine treasures, found in order; rank 10 comes with the ninth.
            items = [item(name, n, f"Find treasure {n}", notes=ranks[n - 1], links=list(link), save=f"treasure:{n}")
                     for n in range(1, 10)]
            items.append(item(name, 10, "Legendary rank", notes=ranks[9], links=list(link),
                              needs={"of": [f"check:challenges/{slug(name)}-9"]}))
        else:
            items = [item(name, n, text, links=list(link)) for n, text in enumerate(ranks, 1)]
        sections.append({"id": slug(name), "name": name, "items": items})
    return sections


def undead_sections(challenges: str, treasure: list[str]) -> list[dict]:
    hunter = undead_bullets(challenges, "Undead Hunter")
    sharp = undead_bullets(challenges, "Undead Sharpshooter")
    horses = undead_bullets(challenges, "Four Horses of the Apocalypse")
    if len(hunter) != 5 or len(sharp) != 5 or len(horses) != 2:
        raise SystemExit(f"unexpected rank counts: {len(hunter)}, {len(sharp)}, {len(horses)}")
    links = {name: [WIKI + page_name] for name, page_name in (
        ("Undead Hunter", "Undead_Hunter_Challenges"), ("Undead Treasure Hunter", "Undead_Treasure_Hunter"),
        ("Undead Sharpshooter", "Undead_Sharpshooter"), ("Four Horses of the Apocalypse", "Four_Horses_of_the_Apocalypse"))}
    sets = {
        "Undead Hunter": [item("Undead Hunter", n, t) for n, t in enumerate(hunter, 1)],
        "Undead Treasure Hunter": [item("Undead Treasure Hunter", n, f"Find treasure {n}", notes=t,
                                        save=f"undead-treasure:{n}") for n, t in enumerate(treasure, 1)],
        "Undead Sharpshooter": [item("Undead Sharpshooter", n, t) for n, t in enumerate(sharp, 1)],
        # The page gives ranks 1-4 as one line: any of the four horses counts for each rank.
        "Four Horses of the Apocalypse": [
            *(item("Four Horses of the Apocalypse", n, "Find and break a horse of the Apocalypse",
                   notes="Any of the four counts for each rank.") for n in range(1, 5)),
            item("Four Horses of the Apocalypse", 5, horses[1]),
        ],
    }
    for name, items in sets.items():
        for it in items:
            it["links"] = list(links[name])
    return [{"id": slug(name), "name": name, "items": items} for name, items in sets.items()]


def write(path: Path, header: str, sections: list[dict]) -> None:
    out = {"name": "Challenges", "group": "Side missions", "order": 25, "sections": sections}
    path.write_text(header + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=120))
    print(f"wrote {path}: {sum(len(s['items']) for s in sections)} challenges in {len(sections)} sets")


def main(base: Path, undead: Path, treasure: Path, packs: Path) -> None:
    (base_text, base_rev), (undead_text, undead_rev), (treasure_text, treasure_rev) = map(page, (base, undead, treasure))
    note = ("# This file is adapted from that page and shared under the same licence (CC BY-SA).\n"
            "# Treasure Hunter ranks tick from a save; the rest are ticked by hand.\n"
            "# Re-running the importer overwrites this file.\n")
    write(packs / "rdr1" / "story" / "checklists" / "challenges.yaml",
          "# Generated by tools/import_rdr1_challenges.py from the Red Dead Wiki page\n"
          f'# "Single-player Challenges in Redemption" (revision {base_rev}), CC BY-SA:\n'
          f"# {WIKI}Single-player_Challenges_in_Redemption\n" + note,
          story_sections(base_sets(base_text)))
    write(packs / "rdr1" / "undead-nightmare" / "checklists" / "challenges.yaml",
          "# Generated by tools/import_rdr1_challenges.py from the Red Dead Wiki pages\n"
          f'# "Undead Nightmare Challenges" (revision {undead_rev}) and "Undead Treasure Hunter"\n'
          f"# (revision {treasure_rev}), CC BY-SA:\n"
          f"# {WIKI}Undead_Nightmare_Challenges\n# {WIKI}Undead_Treasure_Hunter\n" + note,
          undead_sections(undead_text, undead_treasure(treasure_text)))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:5]))
