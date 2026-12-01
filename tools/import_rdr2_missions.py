"""Build the RDR2 story mission checklist from the Red Dead Wiki.

Usage:
    curl -s 'https://reddead.fandom.com/api.php?action=parse&page=Missions_in_Redemption_2&prop=wikitext|revid&format=json' > /tmp/missions.json
    uv run python tools/import_rdr2_missions.py /tmp/missions.json packs

Writes packs/rdr2/story/checklists/story.yaml and strangers.yaml.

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

# The game's own id for each mission, which its PC saves record when a mission is done
# (docs/research/rdr2-save-format.md). The game's text uses each id as the label of the
# mission's title (WNT1 -> "Outlaws from the West"), so every id here was checked against the
# game's own title for it, and all but "Of Men and Angels" were also found in the owner's
# finished save. Ids first came from the definitelynotcrab/rdr2_asl autosplitter table,
# which had a few wrong. Where the game splits a checklist mission into parts, the last part
# is linked.
SAVE_IDS = {
    # Chapter 1
    "Outlaws from the West": "wnt1", "Enter, Pursued by a Memory": "wnt2", "The Aftermath of Genesis": "rprsn",
    "Old Friends": "dst1", "Who the Hell is Leviticus Cornwall?": "wnt4", "Eastward Bound": "mud1",
    # Chapter 2
    "Who is Not Without Sin": "rev1", "A Strange Kindness": "rdtc1", "Exit Pursued by a Bruised Ego": "hnt1",
    "The Spines of America": "rhmr0", "The Sheep and the Goats": "mud4", "Polite Society, Valentine Style": "mud3",
    "Pouring Forth Oil I": "rmud31", "Pouring Forth Oil II": "rmud32", "Pouring Forth Oil III": "rmud33",
    "Pouring Forth Oil IV": "mud6", "A Fisher of Men": "rabi1", "Americans at Rest": "mud2",
    "The First Shall Be Last": "sen1", "Paying a Social Call": "rdst2", "Money Lending and Other Sins I": "rdown1",
    "We Loved Once and True I": "rmary1", "We Loved Once and True II": "rmary2", "We Loved Once and True III": "mry1",
    "Money Lending and Other Sins II": "rdown2", "Money Lending and Other Sins III": "rdown3", "A Quiet Time": "sal1",
    "Blessed are the Meek?": "utp1", "An American Pastoral Scene": "utp2",
    # Chapter 3
    "Further Questions of Female Suffrage": "rsad1", "Friends in Very Low Places": "rchrb",
    "A Short Walk in a Pretty Town": "gry3", "Blood Feuds, Ancient and Modern": "brt3",
    "The Battle of Shady Belle": "rdtc2", "The New South": "fud1", "The Course of True Love I": "rbnp10",
    "American Distillation": "gry1", "An Honest Mistake": "crn1", "The Course of True Love II": "rbnp11",
    "The Course of True Love III": "rbnp12", "Advertising, The New American Art": "brt1",
    "Magicians for Sport": "tre1", "The Fine Joys of Tobacco": "brt2", "Horse Flesh for Dinner": "gry2",
    "Blessed are the Peacemakers": "dst3", "Preaching Forgiveness as He Went": "rxcf1",
    "Sodom? Back to Gomorrah": "mud5", "Money Lending and Other Sins IV": "rstr1",
    # Chapter 4
    "The Joys of Civilization": "mob1", "No, No and Thrice, No": "sus1", "Angelo Bronte, A Man of Honor": "mob2",
    "Help a Brother Out": "rcldn1", "Horsemen, Apocalypses": "odr4", "Urban Pleasures": "mob3",
    "Country Pursuits": "mob4", "Revenge is a Dish Best Eaten": "mob5", "Banking, The Old American Art": "nbd1",
    "The Gilded Cage": "ind1", "A Fine Night of Debauchery": "ind3", "American Fathers I": "rnatv1",
    "American Fathers II": "rnatv2", "Brothers and Sisters, One and All": "rcldn2",
    "Money Lending and Other Sins V": "rstr2", "Lost and Not Quite Found": "gua1",
    "Fatherhood and Other Dreams": "mry3",  # part II; the game splits it in two (rmary3, mry3)
    # Chapter 5
    "Welcome to the New World": "gua2", "A Kind and Benevolent Despot": "fus1", "Savagery Unleashed": "fus2",
    "Hell Hath No Fury": "smg2", "Paradise Mercifully Departed": "gua3", "Dear Uncle Tacitus": "rgng02",
    "Fleeting Joy": "gng1",
    # Chapter 6
    "That's Murfree Country": "rdch3", "A Fork in the Road": "rdopn", "Icarus and Friends": "gng2",
    "The Course of True Love IV": "rbnp20", "Money Lending and Other Sins VI": "rstr31", "Visiting Hours": "gng3",
    "The Course of True Love V": "rbnp21", "Money Lending and Other Sins VII": "rstr33",
    "Just a Social Call": "trn1", "The Delights of Van Horn": "trn2", "A Rage Unleashed": "nts1",
    "Mrs. Sadie Adler, Widow I": "rdst61", "Mrs. Sadie Adler, Widow II": "rdst62", "The Bridge to Nowhere": "trn3",
    "My Last Boy": "ntv3", "Our Best Selves": "trn4", "Red Dead Redemption": "fin1", "Goodbye, Dear Friend": "dst5",
    "The Fine Art of Conversation": "ntv2", "Favored Sons": "nts2", "The King's Son": "nts3",
    "Archeology for Beginners": "ntv1", "Honor, Amongst Thieves": "rmnr1",
    "Do Not Seek Absolution I": "redw21", "Do Not Seek Absolution II": "redw22",
    "Of Men and Angels I": "rcld21", "Of Men and Angels II": "rcld22",  # from the autosplitter only
    # Epilogue
    "The Wheel": "mar1", "Simple Pleasures": "mar5", "Farming, For Beginners": "mr52",
    "Fatherhood, For Beginners": "mr53", "Old Habits": "lar1", "Fatherhood, For Idiots": "mar2",
    "Jim Milton Rides, Again?": "mar4", "Motherhood": "ab21", "Gainful Employment": "sad2",
    "Home of the Gentry?": "rbch12", "The Landowning Classes": "rbch11", "The Best of Women": "rabi22",
    "Good, Honest, Snake Oil": "bou1", "Bare Knuckle Friendships": "mar6", "An Honest Day's Labors": "sad5",
    "Home Improvement for Beginners": "rbch21", "The Tool Box": "mar7", "A New Jerusalem": "be22",
    "A Quick Favor for an Old Friend": "sad3", "Uncle's Bad Day": "mar8", "Trying Again": "rjck2",
    "A Really Big Bastard": "sad4", "A New Future Imagined": "rabi3", "American Venom": "fin2",
}

# Stranger strands -> the game's id for each part, in order, checked against the game's own
# titles ("The Ties That Bind Us - III"). None means no id is known, and a save won't tick it.
STRANGER_IDS = {
    "A Better World, A New Friend": ["rctax1", "rctax2"], "A Bright Bouncing Boy": ["rckpt1", "rckpt2", "rckpt3"],
    "A Fine Night For It": ["rcraw"], "A Fisher of Fish": ["rcfsh1", "rcfsh2"],
    "A Test of Faith": ["rcdin1", "rcdin2"], "All That Glitters": ["reth"], "American Dreams": ["rsklr"],
    "Arcadia for Amateurs": ["rmasn1", "rmasn2", "rmasn3", "rmasn4", "rmasn5"],
    "Duchesses and other Animals": ["rcexo1", "rcexo2", "rcexo3", "rcexo4", "rcexo5", "rcexo6"],
    "Fundraiser": ["refnd"], "Geology for Beginners": ["rcrkf1", "rcrkf2"],
    "He's British, of Course": ["rktty1", "rktty2", "rktty3", "rktty4", "rktty5"],
    "Idealism and Pragmatism for Beginners": ["rmayr1", "rmayr2", "rmayr3"], "No Good Deed": ["rcrle"],
    "Oh, Brother": ["robt1", "robt2", "robt3"], "Smoking and other Hobbies": ["rccig"],
    "The American Inferno, Burnt Out": ["rmllr1", "rmllr2", "rmllr3", "rmllr4", "rmllr5"],
    "The Artist’s Way": ["rfma1", "rfma2", "rfma3", "rfma4"], "The Iniquities of History": ["rslvc1", "rslvc2"],
    "The Mercies of Knowledge": ["rrtl1", "rrtl2", "rrtl3", "rrtl4", "rrtl5", "rrtl6", "rrtl7"],
    "The Noblest of Men, and a Woman": ["rcal11", "rcal1b", "rcal12", "rcal13"],
    "Emmet Granger": ["rgun12"], "Flaco Hernandez": ["rgun2"], "Billy Midnight": ["rgun3"], "Black Belle": ["rgun5"],
    "The Smell of the Grease Paint": ["roddf1", "roddf2"], "The Ties That Bind Us": ["rbwcg1", "rbwcg3", "rbwcg4", "rbwcg6", "rbwcg7"],
    "To the Ends of the Earth": ["rehec2"],
    "The Veteran": ["rwarv1", "rwarv2", "rwarv3", "rwarv4"],
    "The Wisdom of the Elders": ["rhntn1", "rhntn2", "rhntn3", "rhntn4", "rhntn5"],
}
# The game's titles show more parts than the wiki lists for these strands.
GAME_PARTS = {"A Bright Bouncing Boy": 3, "The Ties That Bind Us": 5, "The Noblest of Men, and a Woman": 4}
# Strands whose first part keeps its unnumbered checklist entry (its id predates the extra parts).
FIRST_UNNUMBERED = {"The Noblest of Men, and a Woman"}
PARTS = {"Two": 2, "Three": 3, "Four": 4, "Five": 5, "Six": 6, "Seven": 7}
NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII"]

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
    add_save_ids(sections.values())
    missing = [s["name"] for s in sections.values() if not s["items"]]
    if missing:
        raise SystemExit(f"no missions found for: {', '.join(missing)} (page layout changed?)")
    return list(sections.values())


def add_save_ids(sections) -> None:
    """Link each mission to its save id (save: mission:<id>); stop if the table names a mission the page lacks."""
    names = set()
    for section in sections:
        for item in section["items"]:
            names.add(item["name"])
            if item["name"] in SAVE_IDS:
                links = item.pop("links", None)
                item["save"] = f"mission:{SAVE_IDS[item['name']]}"
                if links:
                    item["links"] = links
    unknown = sorted(set(SAVE_IDS) - names)
    if unknown:
        raise SystemExit(f"SAVE_IDS names missions the page doesn't list: {', '.join(unknown)}")


def build_strangers(wikitext: str) -> list[dict]:
    """The page's "Stranger Side Missions" list, one entry per part, with save links."""
    text = wikitext.split("==Stranger Side Missions==", 1)[1].split("\n==", 1)[0]
    items: list[dict] = []
    seen: set[str] = set()
    for line in text.splitlines():
        m = re.match(r"^(\*+)\s*\[\[([^\]|]+)(?:\|([^\]]+))?\]\](.*)$", line.strip())
        if not m:
            continue
        target, name, rest = m.group(2).strip(), (m.group(3) or m.group(2)).strip(), m.group(4)
        count = re.search(r"(Two|Three|Four|Five|Six|Seven)[ -]parts?", rest, re.I)
        n = max(PARTS[count.group(1).title()] if count else 1, GAME_PARTS.get(name, 0))
        ids = STRANGER_IDS.get(name, [])
        for part in range(n):
            title = f"{name} {NUMERALS[part]}" if n > 1 and not (part == 0 and name in FIRST_UNNUMBERED) else name
            item = {"id": slug(title), "name": title}
            if part < len(ids) and ids[part]:
                item["save"] = f"mission:{ids[part]}"
            item["links"] = [WIKI + quote(target.replace(" ", "_"), safe="_(),'&!.’")]
            items.append(item)
            seen.add(name)
    unknown = sorted(set(STRANGER_IDS) - seen)
    if unknown:
        raise SystemExit(f"STRANGER_IDS names strands the page doesn't list: {', '.join(unknown)}")
    return items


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
    strangers = build_strangers(data["wikitext"]["*"])
    out2 = out.parent / "strangers.yaml"
    body2 = {"name": "Strangers", "group": "Side missions", "order": 20,
             "sections": [{"id": "strangers", "name": "Stranger side missions", "items": strangers}]}
    out2.write_text(header.replace("Re-running", "The honor missions are in story.yaml.\n# Re-running")
                    + yaml.safe_dump(body2, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    print(f"  strangers: {len(strangers)} parts, {sum(1 for i in strangers if 'save' in i)} linked -> {out2}")
    for s in sections:
        print(f"  {s['name']}: {len(s['items'])}")
    print(f"  total: {sum(len(s['items']) for s in sections)} -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
