"""Build the Skyrim Special Edition checklists from UESP (the Unofficial Elder Scrolls Pages).

Usage:
    uv run python tools/import_skyrim_uesp.py --fetch /tmp/uesp   # downloads about 470 pages, one a second
    uv run python tools/import_skyrim_uesp.py /tmp/uesp packs

Writes packs/skyrim/main/checklists/{skill-books,dragon-priest-masks,stones-of-barenziah}.yaml:
  - skill books: the 90 books listed on Skyrim:Skill Books, each with its skill and where its
    copies are, from the book's own page (Game Book template, loc=);
  - Dragon Priest masks: the masks on Skyrim:Armor Artifacts, with the first sentence of each
    mask's page, which says where it is;
  - Stones of Barenziah: the 24 Unusual Gems in the table on Skyrim:No Stone Unturned.

and packs/skyrim/main/checklists/{word-walls,standing-stones}.yaml:
  - word walls: every wall the shout pages (from Skyrim:Dragon Shouts) name, by hold, with the
    shout and word it teaches and the place page's directions; words taught elsewhere left out;
  - Standing Stones: the 13 on Skyrim:Standing Stones and the 6 All-Maker Stones of Solstheim;

and packs/skyrim/main/checklists/achievements.yaml: the 75 achievements on Skyrim:Achievements,
linked to Steam by their order (the n-th is NEW_ACHIEVEMENT_<n>_0), a quest's implying the quest;

and packs/skyrim/main/checklists/quests-<line>.yaml, one per quest line in QUESTLINES (the main
quest, the factions, both sides of the civil war, Daedric, side quests, Dawnguard, Dragonborn):
the quests its UESP index page links ({{Quest Link}}; radiant and miscellaneous ones left out),
each with its page's one-line description.

Each entry also gets its save link (the `skyrim` save format, cairn/saves.py), from the form ids
UESP gives: a skill book is "read:<book>" (either copy where a book has two ids), a mask is
"has:<armor>" (any of its versions: Miraak has six), and a stone is "taken:<reference>", the
placed gem itself, since all 24 share one item. A quest is "quest:<EDITORID>:<stage>|...": the
stages its page's Journal Entries mark "fin" (any of them finishes it), under the editor id its
Quest Header gives. Quests with no such stage, and quests the game runs as one (every fort siege
of the civil war is CWFortSiegeFort), get no link and are ticked by hand.

--fetch uses UESP's MediaWiki API (action=parse, wikitext only); it fetches no images or map
tiles, which aren't under UESP's text licence.

UESP text is licensed CC BY-SA 2.5 (https://creativecommons.org/licenses/by-sa/2.5/). The
generated files are adapted from it, credit UESP, link each entry to its article and are shared
under the same licence: see docs/research/skyrim-sources.md.
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

import yaml

API = "https://en.uesp.net/w/api.php"
WIKI = "https://en.uesp.net/wiki/"
INDEXES = ["Skyrim:Skill Books", "Skyrim:Armor Artifacts", "Skyrim:No Stone Unturned"]
# Quest lines: (checklist id, name, UESP index page, which of its sections hold quests). A section is
# kept when its heading contains one of the words; None keeps every quest on the page. Radiant and
# miscellaneous quests (repeatable jobs and loose objectives) are left out.
QUESTLINES = [
    ("main-quest", "Main quest", "Skyrim:Main Quest", None),
    ("companions", "Companions", "Skyrim:Companions", ["Primary"]),
    ("college-of-winterhold", "College of Winterhold", "Skyrim:College of Winterhold (faction)",
     ["Primary", "Optional", "Master Skill"]),
    ("thieves-guild", "Thieves Guild", "Skyrim:Thieves Guild (faction)", ["Primary", "Special Job", "Other"]),
    ("dark-brotherhood", "Dark Brotherhood", "Skyrim:Dark Brotherhood", ["Primary", "Contract", "Other"]),
    ("civil-war-imperial", "Civil War (Imperial Legion)", "Skyrim:Imperial Legion", None),
    ("civil-war-stormcloak", "Civil War (Stormcloaks)", "Skyrim:Stormcloaks", None),
    ("daedric-quests", "Daedric quests", "Skyrim:Daedric Quests", None),
    ("side-quests", "Side quests", "Skyrim:Side Quests", None),
    ("dawnguard", "Dawnguard", "Skyrim:Dawnguard Quests", ["Main", "Dawnguard", "Vampire", "Side"]),
    ("dragonborn", "Dragonborn", "Skyrim:Dragonborn Quests", ["Main", "Side"]),
]
INDEXES += [page for _, _, page, _ in QUESTLINES]
INDEXES += ["Skyrim:Dragon Shouts", "Skyrim:Standing Stones", "Skyrim:All-Maker Stones", "Skyrim:Achievements",
            "Skyrim:Dwarven Ruins", "Skyrim:Orc Strongholds", "Skyrim:Giant Camps", "Skyrim:Dragon Lairs", "Skyrim:Nordic Ruins", "Skyrim:Military Forts", "Skyrim:Mines", "Skyrim:Military Camps", "Skyrim:Ships", "Skyrim:Other Places", "Skyrim:Daedric Shrines", "Skyrim:Towers", "Skyrim:Camps", "Skyrim:Caves", "Skyrim:Landmarks", "Skyrim:Settlements", "Skyrim:Shrines", "Skyrim:Dragon Mounds", "Skyrim:Inns", "Skyrim:Stables", "Skyrim:Crimson Nirnroot",
            "Skyrim:Unique Weapons", "Skyrim:Unique Armor",
            "Skyrim:Quest Items", "Skyrim:Shadowmarks (Thieves Guild)", "Skyrim:Black Book (book)",
            "Skyrim:Elder Scroll", "Skyrim:Lost to the Ages", "Skyrim:Houses", "Skyrim:Treasure Maps"]
# Where a shout's page says a word is learned somewhere that isn't a word wall: the Greybeards
# and Paarthurnax teach it, a dragon or a Daedric Prince does, or it comes with a quest scene.
NOT_WALLS = {"Skyrim:High Hrothgar", "Skyrim:Sky Haven Temple", "Skyrim:Sovngarde (place)", "Skyrim:Soul Cairn",
             "Skyrim:Durnehviir (dragon)", "Skyrim:Hermaeus Mora"}
LICENCE = ("# Adapted from UESP (https://en.uesp.net/), licensed CC BY-SA 2.5\n"
           "# (https://creativecommons.org/licenses/by-sa/2.5/), and shared under the same licence.\n"
           "# Each entry links to the UESP article it came from. Re-running the importer overwrites this file.\n")
LINK = re.compile(r"\[\[:?([^\]|#]*)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
# Content markers UESP puts after a place: which add-on it needs.
ADDONS = {"DB": "Dragonborn", "DG": "Dawnguard", "HF": "Hearthfire", "CC": "Creation Club"}


def file_name(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") + ".json"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def link(title: str) -> str:
    return WIKI + urllib.parse.quote(title.strip().replace(" ", "_"), safe="_(),'!.:")


def plain(text: str) -> str:
    """Wikitext -> short readable text."""
    s = re.sub(r"<!--.*?-->|<ref[^>]*?/>|<ref.*?</ref>", "", text, flags=re.S)
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", "", s)
    s = re.sub(r"\[\[:File:[^\]]*\]\]", "", s)  # "image" links to screenshots
    s = re.sub(r"\(\s*(/\s*)?\)", "", s)
    s = re.sub(r"\{\{(DB|DG|HF|CC)\}\}", lambda m: f" ({ADDONS[m.group(1)]})", s)
    s = re.sub(r"\{\{ID\|([0-9a-fA-Fx]+)\}\}", r"\1", s)
    for _ in range(3):
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = LINK.sub(lambda m: (m.group(2) or m.group(1).split(":", 1)[-1]).strip(), s)
    s = re.sub(r"<[^>]+>|'''|''|†", "", s)
    return re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\s+", " ", s)).strip()


def get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": "Cairn pack importer (self-hosted progress tracker)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_page(title: str, dest: Path) -> dict:
    data = get({"action": "parse", "page": title, "prop": "wikitext|revid", "redirects": 1})
    if "error" in data:
        raise SystemExit(f"UESP: {title}: {data['error'].get('info')}")
    dest.write_text(json.dumps(data), encoding="utf-8")
    time.sleep(1)
    return data


def fetch(out: Path) -> None:
    (out / "pages").mkdir(parents=True, exist_ok=True)
    for title in INDEXES:
        fetch_page(title, out / file_name(title))
    data = Data(out, pages=False)
    titles = [f"Skyrim:{b}" for b in data.book_titles()] + [t for t, _ in data.mask_titles()]
    titles += [t for line in QUESTLINES for _, quests in quest_sections(data, line) for t in quests]
    titles += data.shout_titles()
    titles += [t for index in PLACE_LISTS for t, _ in data.ruin_titles(index)]
    titles += data.artifact_titles()
    titles += [t for _, t in data.black_book_titles()]
    titles += [t for _, t in data.unique_titles()]
    titles += [row["title"] for row in treasure_map_rows(data)]
    titles = [t for t in dict.fromkeys(titles) if not (out / "pages" / file_name(t)).exists()]
    for title in titles:
        fetch_page(title, out / "pages" / file_name(title))
    # The word walls' places are named on the shout pages just fetched.
    data = Data(out)
    places = [t for t in word_wall_places(data) if not (out / "pages" / file_name(t)).exists()]
    for title in places:
        fetch_page(title, out / "pages" / file_name(title))
    titles += places
    print(f"fetched {len(INDEXES)} index pages and {len(titles)} pages into {out}")


class Data:
    def __init__(self, src: Path, pages: bool = True):
        self.src = src
        self.revs: dict[str, int] = {}
        self.pages: dict[str, str] = {}
        self.index = {t: self._read(src / file_name(t)) for t in INDEXES}
        if pages:
            for f in sorted((src / "pages").glob("*.json")):
                title, text = self._read(f)
                self.pages[title] = text

    def _read(self, path: Path) -> tuple[str, str]:
        parse = json.loads(path.read_text(encoding="utf-8"))["parse"]
        self.revs[parse["title"]] = parse.get("revid", 0)
        for r in parse.get("redirects", []):  # fetched under a name that redirects
            self.pages[r["from"]] = parse["wikitext"]["*"]
        return parse["title"], parse["wikitext"]["*"]

    def text(self, index: str) -> str:
        return self.index[index][1]

    def page(self, title: str) -> str:
        if title not in self.pages:
            raise SystemExit(f"missing page {title!r}: run --fetch first")
        return self.pages[title]

    def book_titles(self) -> list[str]:
        return re.findall(r"\{\{Book Normal\|([^|}]+)", self.text("Skyrim:Skill Books"))

    def shout_titles(self) -> list[str]:
        return [f"Skyrim:{s.strip()}" for s in
                re.findall(r"\{\{Shout Entry\|([^}|]+)", self.text("Skyrim:Dragon Shouts"))]

    def ruin_titles(self, index: str = "Skyrim:Dwarven Ruins") -> list[tuple[str, str | None]]:
        """[(place page, the place it is part of or None)] in a list page's order (Skyrim:Dwarven
        Ruins, Orc Strongholds, Giant Camps); a place listed one level in (::) is part of the one
        above it (Blackreach's halls). Only the part of the page other pages include (<onlyinclude>)
        is read, and of a page in PLACE_SECTIONS only those sections."""
        text = self.text(index)
        if m := re.search(r"<onlyinclude>(.*?)(?:</onlyinclude>|\Z)", text, flags=re.S):
            text = m.group(1)  # Military Camps lists unused camps after it
        if index in PLACE_SECTIONS:
            text = "".join(body for heading, body in re.findall(r"^===?([^=\n].*?)===?\s*$(.*?)(?=^===?[^=]|\Z)", text,
                                                                  flags=re.M | re.S)
                           if any(want in heading for want in PLACE_SECTIONS[index]))
        out, top = [], None
        for depth, name in re.findall(r"^(?:</noinclude>)?(:+)\{\{Place Link\|([^}|]+)", text, flags=re.M):
            title = f"Skyrim:{name.replace(chr(0x200e), '').strip()}"  # Landmarks has a stray LTR mark
            if len(depth) == 1:
                top = title
            out.append((title, top if len(depth) > 1 else None))
        return out

    def artifact_titles(self) -> list[str]:
        """Every page the Daedric Quests table links as a reward: the artifacts, and the other
        rewards a quest may give instead (an axe, a follower), which the importer then drops."""
        rows = table_rows(self.text("Skyrim:Daedric Quests"))
        return [t for row in rows for t, _ in LINK.findall(row[2]) if t.startswith("Skyrim:")]

    def unique_titles(self) -> list[tuple[str, str]]:
        """[(section, item page)] from Skyrim:Unique Weapons and Unique Armor, in their order:
        each item is a level-3 heading under its kind (Bows, Daggers, Armor). Creation Club items
        (marked {{CC}}) are left out, like its houses."""
        out = []
        for index in UNIQUE_LISTS:
            section = None
            for line in self.text(index).splitlines():
                if m := re.match(r"^==([^=].*?)==\s*$", line):
                    section = m.group(1).strip()
                elif (m := re.match(r"^===\[\[(Skyrim:[^|\]]+)(?:\|[^\]]*)?\]\](.*?)===\s*$", line)) and "{{CC" not in m.group(2):
                    out.append((section, m.group(1).strip()))
        return out

    def black_book_titles(self) -> list[tuple[str, str]]:
        """[(name, page title)] for the Black Books, in the compilation's order."""
        return [(n.strip(), f"Skyrim:{t.strip()}")
                for n, t in re.findall(r"^\|([^|=\n]+)\|([^|\n]+)\|\s*$", self.text("Skyrim:Black Book (book)"), flags=re.M)]

    def mask_titles(self) -> list[tuple[str, str | None]]:
        """[(page title, add-on or None)] for the masks under Dragon Priest Masks."""
        body = self.text("Skyrim:Armor Artifacts")
        body = body[body.index("Dragon Priest Masks=="):]
        end = re.search(r"^==[^=]", body[3:], flags=re.M)
        body = body[: end.start() + 3] if end else body
        out = []
        for m in re.finditer(r"^===\[\[([^\]|]+)\|[^\]]*\]\](\{\{(\w+)\}\})?===", body, flags=re.M):
            out.append((m.group(1), ADDONS.get(m.group(3) or "")))
        return out


def template_field(text: str, field: str) -> str | None:
    """A template's field written on its own line (|field=...): up to the next field or the end of
    the template, which may close on the field's own last line."""
    m = re.search(rf"^\|{field}=", text, flags=re.M)
    if not m:
        return None
    depth, i = 0, m.end()
    while i < len(text):
        if text.startswith("{{", i):
            depth, i = depth + 1, i + 2
        elif text.startswith("}}", i):
            if depth == 0:
                break
            depth, i = depth - 1, i + 2
        elif text.startswith("\n|", i) and depth == 0:
            break
        else:
            i += 1
    return text[m.end():i].strip()


# UESP writes an add-on's form ids with "xx" for the load order slot; these are its usual slots.
ADDON_SLOTS = {"Dawnguard": "02", "Hearthfire": "03", "Dragonborn": "04"}


def form_id(text: str, raw: str) -> str | None:
    """'0001afea' -> '0001AFEA'; 'xx0240fe' on a Dragonborn page -> '040240FE'."""
    raw = raw.strip()
    if raw.lower().startswith("xx"):
        m = re.search(r"\{\{Mod Header\|(\w+)", text)
        slot = ADDON_SLOTS.get(m.group(1)) if m else None
        if slot is None:
            return None
        raw = slot + raw[2:]
    return raw.upper() if re.fullmatch(r"[0-9A-Fa-f]{8}", raw) else None


def book_name(title: str) -> str:
    return re.sub(r"\s*\(book\)$", "", title.split(":", 1)[-1])


def skill_books(data: Data) -> tuple[list[dict], list[str]]:
    by_skill: dict[str, list[dict]] = {}
    titles = []
    for name in data.book_titles():
        title = f"Skyrim:{name}"
        text = data.page(title)
        skill = template_field(text, "skill")
        loc = template_field(text, "loc") or ""
        if not skill:
            raise SystemExit(f"{title}: no skill")
        places = [plain(p) for p in re.split(r"^\*", loc, flags=re.M) if plain(p)]
        item = {"id": slug(book_name(name)), "name": book_name(name)}
        if places:
            item["notes"] = ("Copies: " if len(places) > 1 else "") + "; ".join(places)
        item["links"] = [link(title)]
        ids = [form_id(text, v) for v in re.findall(r"^\|id\d*=([^\n|]*)", text, flags=re.M)]
        if ids := [i for i in ids if i]:
            item["save"] = "read:" + "|".join(dict.fromkeys(ids))
        by_skill.setdefault(plain(skill), []).append(item)
        titles.append(title)
    sections = [{"id": slug(s), "name": s, "items": sorted(items, key=lambda i: i["name"].lower())}
                for s, items in sorted(by_skill.items())]
    return sections, titles


def heading(line: str) -> str | None:
    m = re.match(r"^(=+)\s*(.*?)\s*=+\s*$", line)
    return m.group(2) if m else None


def quest_sections(data: Data, line: tuple) -> list[tuple[str, list[str]]]:
    """[(section name, [quest page titles])] for one quest line, in the index page's order."""
    _, name, page, keep = line
    text = data.text(page)
    if page == "Skyrim:Daedric Quests":  # a table: the quest is each row's first link
        rows = table_rows(text)
        return [("Daedric quests", [f"Skyrim:{LINK.match(r[0]).group(1).split(':', 1)[1].strip()}"
                                    for r in rows if LINK.match(r[0]) and "part of" not in r[0]])]
    sections: list[tuple[str, list[str]]] = []
    current, kept = name, keep is None
    for raw in text.split("\n"):
        if (h := heading(raw)) is not None:
            current = plain(re.sub(r"\{\{Anchor\|([^}]*)\}\}", r"\1", h)).strip() or name
            kept = keep is None or any(k in h for k in keep)
            if "{{DB" in h and page == "Skyrim:Side Quests":
                kept = False  # Dragonborn's side quests are under Dragonborn
            if re.search(r"Radiant|Miscellaneous", h):
                kept = False
            continue
        if not kept:
            continue
        for q in re.findall(r"\{\{Quest Link\|([^}|]+)", raw):
            if not sections or sections[-1][0] != current:
                sections.append((current, []))
            sections[-1][1].append(f"Skyrim:{q.strip()}")
    return sections


def templates(text: str, name: str) -> list[str]:
    """The bodies of every {{name ...}} in the text, nested templates included."""
    out, at = [], 0
    while (start := text.find("{{" + name, at)) != -1:
        depth, i = 0, start
        while i < len(text):
            if text.startswith("{{", i):
                depth, i = depth + 1, i + 2
            elif text.startswith("}}", i):
                depth, i = depth - 1, i + 2
                if depth == 0:
                    break
            else:
                i += 1
        out.append(text[start + 2 + len(name):i - 2])
        at = i
    return out


def finishing_stages(text: str) -> dict[str, list[int]]:
    """{editor id: stages marked fin} from a quest page's Journal Entries tables. A table starts
    may give id=<editor id> (else its stages, under "", are the page's own quest); a row
    "|!|<name>|<editor id>" moves on to another quest."""
    out: dict[str, list[int]] = {}
    for body in templates(text, "Journal Entries"):
        current = ""
        for line in body.split("\n"):
            if m := re.match(r"\|\s*id\s*=\s*([A-Za-z0-9_]+)", line):
                current = m.group(1)
            elif m := re.match(r"\|!\|[^|]*\|\s*([A-Za-z0-9_]+)", line):
                current = m.group(1)
            elif (m := re.match(r"\|(\d+)(?::\d+)?\|([^|]*)\|", line)) and "fin" in m.group(2):
                out.setdefault(current, [])
                if int(m.group(1)) not in out[current]:
                    out[current].append(int(m.group(1)))
    return out


def quest_name(title: str) -> str:
    return re.sub(r"\s*\(quest\)$", "", title.split(":", 1)[1])


def quests(data: Data, line: tuple, skip: set[str] = frozenset()) -> tuple[list[dict], int]:
    """A quest line's sections, each quest linked to the stages that finish it; and how many
    quests have no finishing stage on their page (left without a save link). Quests in skip
    (page titles) belong to another quest line."""
    sections, seen, unlinked = [], set(), 0
    for name, titles in quest_sections(data, line):
        sid = slug(name)
        while sid in {s["id"] for s in sections}:
            sid += "-2"
        items = []
        for title in titles:
            if title in skip:
                continue
            text = data.page(title)
            item = {"id": slug(quest_name(title)), "name": quest_name(title)}
            if item["id"] in seen:
                continue  # listed twice on the index page
            seen.add(item["id"])
            header = (templates(text, "Quest Header") or [""])[0]
            if desc := template_field(header + "\n|", "description"):
                item["notes"] = plain(desc)
            item["links"] = [link(title)]
            ids = re.split(r"<br\s*/?>|,|/", template_field(header + "\n|", "ID") or "")
            ids = [i.strip() for i in ids if re.fullmatch(r"[A-Za-z0-9_]+", i.strip())]
            stages = finishing_stages(text)
            if ids and stages.get("") and ids[0] not in stages:
                stages[ids[0]] = stages.pop("")
            editor = next((i for i in ids if stages.get(i)), None) or next((e for e in stages if e), None)
            if editor:
                item["save"] = "quest:" + "|".join(f"{editor.upper()}:{st}" for st in stages[editor])
            else:
                unlinked += 1
            items.append(item)
        if items:
            sections.append({"id": sid, "name": name, "items": items})
    return sections, unlinked


def first_sentence(text: str) -> str:
    body = re.sub(r"<noinclude>.*?</noinclude>|<includeonly>.*?</includeonly>", "", text, flags=re.S)
    start = body.index("}}", body.index("Artifact Summary")) + 2
    para = plain(body[start:].strip().split("\n\n")[0])
    m = re.match(r"(.+?\.)(\s|$)", para)
    return m.group(1) if m else para


# Unique weapons and armour: the item lists, each item's page an {{Artifact Summary}} and a paragraph
# saying where it is.
UNIQUE_LISTS = ["Skyrim:Unique Weapons", "Skyrim:Unique Armor"]


def unique_notes(text: str) -> str:
    """The paragraph after the summary (the page's own, not only what other pages include): where
    the item is and how to get it, cut to its first three sentences."""
    body = re.sub(r"<includeonly>.*?</includeonly>|</?noinclude>|__NOTOC__", "", text, flags=re.S)
    start, depth = body.index("{{Artifact Summary"), 0
    for i in range(start, len(body) - 1):  # to the summary's own closing braces
        pair = body[i:i + 2]
        depth += pair == "{{"
        depth -= pair == "}}"
        if pair == "}}" and depth == 0:
            start = i + 2
            break
    para = plain(drop_files(body[start:].strip()).split("\n\n")[0])
    sentences = re.findall(r".+?\.(?=\s+[A-Z(]|$)", para)
    return " ".join(x.strip() for x in sentences[:3]) if sentences else para


def shrine_entries(text: str) -> list[dict]:
    """Every shrine Skyrim:Shrines describes: a ===place=== under each ==Shrine of <Divine>==, with
    its first two sentences and UESP's game coordinates ("game": (x, y)) where it gives them for
    Skyrim, or "solstheim": (x, y) on Dragonborn's map. Ids are the Divine and the place."""
    out, seen = [], set()
    for deity, body in re.findall(r"^==\{\{Anchor\|Shrine of ([^}]+)\}\}.*?==\s*$(.*?)(?=^==[^=]|\Z)", text,
                                  flags=re.M | re.S):
        for place, sub in re.findall(r"^===([^=\n].*?)===\s*$(.*?)(?=^===?[^=]|\Z)", body, flags=re.M | re.S):
            place = place.strip()
            key = slug(f"{deity} {place}")
            while key in seen:
                key += "-2"
            seen.add(key)
            para = plain(drop_files(re.split(r"'''Offerings'''|\{\{Map Link|\{\{New", sub)[0]))
            sentences = re.findall(r".+?\.(?=\s+[A-Z(]|$)", para)
            entry = {"id": key, "deity": deity, "place": place,
                     "notes": " ".join(x.strip() for x in sentences[:2]) if sentences else para}
            if m := re.search(r"\{\{Map Link\|(map=Dragonborn\|)?x=(-?\d+)\|y=(-?\d+)", sub):
                entry["solstheim" if m.group(1) else "game"] = (int(m.group(2)), int(m.group(3)))
            out.append(entry)
    return out


def divine_shrines(data: Data) -> list[dict]:
    """The shrines of the Divines, a section per Divine."""
    sections: dict[str, list[dict]] = {}
    for e in shrine_entries(data.text("Skyrim:Shrines")):
        sections.setdefault(e["deity"], []).append(
            {"id": e["id"], "name": f"Shrine of {e['deity']} ({e['place']})", "notes": e["notes"],
             "links": [link("Skyrim:Shrines") + "#Shrine_of_" + e["deity"]]})
    return [{"id": slug(d), "name": d, "items": items} for d, items in sections.items()]


def mound_entries(text: str) -> list[dict]:
    """The dragon mounds in Skyrim:Dragon Mounds' Locations table: name, hold, notes and UESP's game
    coordinates where it gives them (it leaves the two on Solstheim blank)."""
    out = []
    for cells in table_rows(text[text.index("==Locations=="):]):
        name = re.search(r"\{\{Anchor\|([^}]+)\}\}", cells[0]).group(1)
        entry = {"id": slug(name), "name": name, "hold": plain(cells[1]),
                 "notes": plain(cells[4].split("}}|", 1)[-1])}
        if m := re.search(r"x=(-?\d+)\|y=(-?\d+)", cells[0]):
            entry["game"] = (int(m.group(1)), int(m.group(2)))
        out.append(entry)
    return out


def dragon_mounds(data: Data) -> list[dict]:
    """The dragon mounds by hold."""
    by_hold: dict[str, list[dict]] = {}
    for e in mound_entries(data.text("Skyrim:Dragon Mounds")):
        by_hold.setdefault(e["hold"], []).append(
            {"id": e["id"], "name": f"Dragon mound ({e['name']})", "notes": e["notes"],
             "links": [link("Skyrim:Dragon Mounds") + "#" + e["name"].replace(" ", "_").replace("'", "%27")]})
    return [{"id": slug(h), "name": h, "items": by_hold[h]} for h in sorted(by_hold, key=HOLDS.index)]


def inns(data: Data) -> list[dict]:
    """The inns in Skyrim:Inns' table (not its "Other" taverns, which the game doesn't count) by
    hold: where each is, its innkeeper and UESP's details."""
    text = data.text("Skyrim:Inns")
    by_hold: dict[str, list[dict]] = {}
    for row in table_rows(text[:text.index("===Other===")]):
        cells = [re.sub(r"\{\{DB\}\}", "", c).strip() for c in "||".join(row).split("||")]
        hold = re.sub(r"\s*\(region\)$", "", plain(cells[0]))
        title = LINK.findall(cells[1])[0][0].replace("SR:", "Skyrim:")
        name = plain(cells[1])
        where = plain(cells[2])
        if not re.match(r"(North|South|East|West)", where):
            where = "In " + where
        notes = f"{where}. Innkeeper: {plain(cells[3])}."
        if len(cells) > 5 and plain(cells[5]):
            notes += " " + plain(cells[5])
        by_hold.setdefault(hold, []).append({"id": slug(name), "name": name, "notes": notes, "links": [link(title)]})
    return [{"id": slug(h), "name": h, "items": by_hold[h]} for h in sorted(by_hold, key=HOLDS.index)]


def unique_items(data: Data, taken: set[str]) -> list[dict]:
    """A section per kind (Bows, Daggers, ..., Armor). One is done when an inventory holds it
    (has:), unless another list already ticks from that item (a save fact ticks one entry)."""
    sections: dict[str, list[dict]] = {}
    for section, title in data.unique_titles():
        text = data.page(title)
        name = re.sub(r"\s*\((item|weapon|armor)\)$", "", title.split(":", 1)[1])
        item = {"id": slug(name), "name": name, "notes": unique_notes(text), "links": [link(title)]}
        fid = form_id(text, template_field(text, "objectid") or "")
        if fid and f"has:{fid}" not in taken:
            item["save"] = f"has:{fid}"
        sections.setdefault(section, []).append(item)
    return [{"id": slug(name), "name": name, "items": items} for name, items in sections.items()]


def masks(data: Data) -> tuple[list[dict], list[str]]:
    base, addon = [], []
    titles = []
    for title, extra in data.mask_titles():
        name = re.sub(r"\s*\(item\)$", "", title.split(":", 1)[-1])
        text = data.page(title)
        item = {"id": slug(name), "name": name, "notes": first_sentence(text), "links": [link(title)]}
        ids = [form_id(text, template_field(text, "objectid") or "")]
        if not ids[0]:  # a leveled mask (Miraak): every version's id is in its table
            ids = [form_id(text, v) for v in re.findall(r"\b(xx[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b", text)]
        if ids := [i for i in ids if i]:
            item["save"] = "has:" + "|".join(dict.fromkeys(ids))
        (addon if extra else base).append(item)
        titles.append(title)
    return [{"id": "base", "name": "Skyrim", "items": base},
            {"id": "dragonborn", "name": "Dragonborn", "items": addon}], titles


def table_rows(body: str) -> list[list[str]]:
    table = re.search(r"\{\|.*?\n\|\}", body, flags=re.S).group(0)
    rows = []
    for chunk in re.split(r"\n\|-[^\n]*", table)[1:]:
        cells = [c[1:].strip() for c in chunk.strip().split("\n") if c.startswith("|") and not c.startswith("|}")]
        if cells:
            rows.append(cells)
    return rows


def stones(data: Data) -> list[dict]:
    items, seen = [], set()
    for where, notes, quest, refid in table_rows(data.text("Skyrim:No Stone Unturned")):
        place = LINK.match(notes) or LINK.search(where)
        name = plain(place.group(0))
        key = slug(name)
        while key in seen:
            key += "-2"
        seen.add(key)
        text = plain(notes)
        if not notes.startswith("[[") or plain(where) not in text:
            text = f"{plain(where)}: {text}"
        if "†" in where:
            text += " Marked as stolen unless your faction rank allows it."
        if plain(quest):
            text += f" Related quest: {plain(quest)}."
        item = {"id": key, "name": name, "notes": text, "links": [link("Skyrim:No Stone Unturned")]}
        if ref := form_id("", plain(refid)):
            item["save"] = f"taken:{ref}"
        items.append(item)
    if len(items) != 24:
        raise SystemExit(f"expected 24 Stones of Barenziah, found {len(items)}")
    return items


def word_wall_places(data: Data) -> dict[str, dict]:
    """{place page: {"name", "words": [(shout, n, word)], "how": quest note}} for every word wall
    the shout pages name, in the order of the shouts. n is 0 where one wall teaches all three."""
    walls: dict[str, dict] = {}
    for title in data.shout_titles():
        text = data.page(title)
        for n in (1, 2, 3):
            loc = template_field(text, f"location{n}")
            if not loc or "Alduin's Bane" in loc or loc.startswith("Taught"):
                continue  # Dragonrend comes from an Elder Scroll; Bend Will's last words from a Prince
            m = LINK.search(loc)
            page = m and m.group(1).strip().replace("_", " ")
            if not page or page.replace("Skyrim: ", "Skyrim:") in NOT_WALLS:
                continue
            wall = walls.setdefault(page, {"name": plain(m.group(0)), "words": [], "how": ""})
            if re.search(r"all (three )?words", loc, flags=re.I):  # one wall teaches the whole shout
                wall["words"].append((title.split(":", 1)[1], 0, ""))
            else:
                wall["words"].append((title.split(":", 1)[1], n, template_field(text, f"word{n}") or ""))
            rest = plain(loc[m.end():])
            if "quest locked" in rest:
                wall["how"] = "Opens with a quest."
            elif m2 := re.search(r"\(during (.+?)\)", rest):
                wall["how"] = f"Reached during {m2.group(1)}."
    return walls


# Holds in the order the sections list them, then Solstheim; a wall in another realm (Apocrypha) goes last.
# Places whose page gives no hold.
REGIONS = {"Skyrim:Ironbind Barrow": "Winterhold"}
HOLDS = ["Haafingar", "Hjaalmarch", "The Pale", "Winterhold", "The Reach", "Whiterun Hold", "Eastmarch",
         "Falkreath Hold", "The Rift", "Solstheim"]


def word_walls(data: Data) -> list[dict]:
    by_region: dict[str, list[dict]] = {}
    for page, wall in word_wall_places(data).items():
        text = data.page(page)
        summary = (templates(text, "Place Summary") or [""])[0] + "\n|"
        region = re.sub(r"\s*\((region|hold)\)$", "", plain(template_field(summary, "region") or ""))
        region = REGIONS.get(page, region)
        if region not in HOLDS:
            region = "Other realms"
        shouts = {shout for shout, _, _ in wall["words"]}
        if len(wall["words"]) == 1:
            shout, n, w = wall["words"][0]
            words = f"{shout}, all three words" if n == 0 else f"{shout}, word {n}" + (f" ({w})" if w else "")
        else:
            words = "; ".join(sorted(shouts))
        where = plain(re.sub(r"<br\s*/?>", "; ", template_field(summary, "location") or ""))
        notes = " ".join(x for x in (words + ".", where + ("." if where and not where.endswith(".") else ""),
                                     wall["how"]) if x)
        name = re.sub(r"\s*\(place\)$", "", wall["name"])
        by_region.setdefault(region, []).append(
            {"id": slug(name), "name": name, "notes": notes, "links": [link(page)]})
    order = HOLDS + ["Other realms"]
    return [{"id": slug(r), "name": r, "items": by_region[r]} for r in sorted(by_region, key=order.index)]


# The place lists made into checklists by hold: page -> (checklist, name, order, category).
PLACE_LISTS = {"Skyrim:Dwarven Ruins": ("dwarven-ruins", "Dwarven ruins", 60, "dwarven_ruins"),
               "Skyrim:Orc Strongholds": ("orc-strongholds", "Orc strongholds", 61, "orc_strongholds"),
               "Skyrim:Giant Camps": ("giant-camps", "Giant camps", 62, "giant_camps"),
               "Skyrim:Dragon Lairs": ("dragon-lairs", "Dragon lairs", 63, "dragon_lairs"),
               "Skyrim:Nordic Ruins": ("nordic-ruins", "Nordic ruins", 59, "nordic_ruins"),
               "Skyrim:Military Forts": ("forts", "Forts", 64, "forts"),
               "Skyrim:Mines": ("mines", "Mines", 65, "mines"),
               "Skyrim:Military Camps": ("military-camps", "Military camps", 66, "military_camps"),
               "Skyrim:Ships": ("ships", "Ships and shipwrecks", 67, "ships"),
               "Skyrim:Other Places": ("docks-and-lighthouses", "Docks and lighthouses", 68, "docks"),
               "Skyrim:Daedric Shrines": ("daedric-shrines", "Daedric shrines", 69, "daedric_shrines"),
               "Skyrim:Towers": ("towers", "Towers", 70, "towers"),
               "Skyrim:Camps": ("camps", "Bandit and Forsworn camps", 71, "camps"),
               "Skyrim:Caves": ("caves", "Caves", 72, "caves"),
               "Skyrim:Landmarks": ("landmarks", "Landmarks", 73, "landmarks"),
               "Skyrim:Settlements": ("settlements", "Towns, farms and settlements", 58, "settlements"),
               "Skyrim:Stables": ("stables", "Stables", 77, "stables")}
# Places whose Place Summary gives no hold (region=None, or none at all), by where UESP's text puts them.
PLACE_REGION = {"Skyrim:Last Vigil": "The Rift",           # "Northeast of Riften"
                "Skyrim:Shrine of Nocturnal": "The Rift",  # the Ragged Flagon's cistern, beneath Riften
                "Skyrim:Nightingale Hall": "The Rift"}     # "Directly south of Riften"
# Lists of which only some sections are wanted (Other Places also has cellars and a library).
PLACE_SECTIONS = {"Skyrim:Other Places": ["Docks", "Lighthouses"],
                  # Settlements also lists the Orc strongholds and the houses' estates, which have their own lists
                  "Skyrim:Settlements": ["Towns", "Minor Settlements", "Farms", "Wheat Mills", "Wood Mills", "Shacks"]}


def dwarven_ruins(data: Data, index: str = "Skyrim:Dwarven Ruins") -> list[dict]:
    """The places a list page names (the Dwarven ruins, by default) by hold, each with its page's
    directions, or its description where it gives none (the Orc strongholds); a place within
    another (Blackreach's halls) is in that one's notes."""
    parts: dict[str, list[str]] = {}
    for title, top in data.ruin_titles(index):
        if top:
            parts.setdefault(top, []).append(title.split(":", 1)[1])
    by_region: dict[str, list[dict]] = {}
    for title, top in data.ruin_titles(index):
        if top:
            continue
        summary = (templates(data.page(title), "Place Summary") or [""])[0] + "\n|"
        region = re.sub(r"\s*\((region|hold)\)$", "", plain(template_field(summary, "region") or ""))
        region = PLACE_REGION.get(title, region)
        if region not in HOLDS:
            region = "Other realms"
        where = plain(re.sub(r"</?br\s*/?>", "; ", template_field(summary, "location") or "")).replace(",;", ";")
        if where and not re.search(r"\bof\b|;|\b(in|on|at|beneath|near|outside|through|between)\b|most\b",
                                   where, flags=re.I):
            where = "In " + where  # a mine's location is the settlement it's in: "Darkwater Crossing"
        where = where[:1].upper() + where[1:]  # "between Shor's Stone and Snapleg Cave"
        if not where:
            where = plain(template_field(summary, "description") or "")
            where = where[:1].upper() + where[1:]
        notes = where + ("." if where and not where.endswith(".") else "")
        if title in parts:
            notes = (notes + " " if notes else "") + "Within it: " + ", ".join(parts[title]) + "."
        name = re.sub(r" \(place\)$", "", title.split(":", 1)[1])  # "Bleak Falls Barrow (place)"
        by_region.setdefault(region, []).append({"id": slug(name), "name": name, **({"notes": notes} if notes else {}),
                                                 "links": [link(title)]})
    order = HOLDS + ["Other realms"]
    return [{"id": slug(r), "name": r, "items": by_region[r]} for r in sorted(by_region, key=order.index)]


def crimson_plants(rest: str) -> list[str]:
    """One description per plant from a Crimson Nirnroot line's text: "2 near the entrance, 1 outside
    top exit. From the lower end of the stairway, 1 to the west and 1 to the south"."""
    out = []
    for sentence in re.split(r"(?<=\.)\s+", rest.strip()):
        sentence = sentence.rstrip(".")
        m = re.match(r"([A-Z][^0-9]*?),\s+(?=\d)", sentence)  # "From the lower end of X, 1 to the west"
        prefix = m.group(1) + ": " if m else ""
        sentence = sentence[m.end():] if m else sentence
        for part in re.split(r"(?:,\s+|\s+and\s+)(?=\d+ )", sentence):
            m2 = re.match(r"(\d+) (.*)", part.strip(), re.S)
            if not m2:
                continue
            n, what = int(m2.group(1)), prefix + m2.group(2).strip().rstrip(",")
            if n == 2 and "(left and right)" in what:
                out += [what.replace("left and right", s) for s in ("left", "right")]
            elif n > 1:
                out += [f"{what} ({i} of {n})" for i in range(1, n + 1)]
            else:
                out.append(what)
    return out


def crimson_nirnroot(data: Data) -> list[dict]:
    """Blackreach's 44 Crimson Nirnroot plants, a section per landmark in the page's order."""
    body = data.text("Skyrim:Crimson Nirnroot")
    body = body[body.index("==Plants=="):]
    end = re.search(r"^==[^=]", body[3:], flags=re.M)
    body = body[: end.start() + 3] if end else body
    sections = []
    for line in re.findall(r"^\* (.*)$", body, flags=re.M):
        head, _, rest = plain(line).partition(": ")
        items = []
        for n, what in enumerate(crimson_plants(rest), 1):
            name, _, more = what.partition(", ") if len(what) > 60 else (what, "", "")
            item = {"id": f"{slug(head)}-{n}", "name": name[0].upper() + name[1:]}
            if more:  # a long description: how to reach it goes in the notes
                item["notes"] = more[0].upper() + more[1:] + "."
            items.append(item | {"links": [link("Skyrim:Crimson Nirnroot")]})
        sections.append({"id": slug(head), "name": head, "items": items})
    return sections


def template_args(body: str) -> dict[str, str]:
    """A template body's named fields, split at the | that aren't inside a nested template or link
    (several may share a line: |id=...|weight=...)."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(body):
        if body.startswith(("{{", "[["), i):
            depth += 1
        elif body.startswith(("}}", "]]"), i) and depth:
            depth -= 1
        elif ch == "|" and depth == 0:
            parts.append(body[start:i])
            start = i + 1
    parts.append(body[start:])
    return {k.strip(): v.strip() for k, _, v in (p.partition("=") for p in parts[1:]) if _}


def dragon_claws(data: Data) -> list[dict]:
    """The Dragon Claws table on Skyrim:Quest Items: where each is, its door's combination and quest.
    A claw is done when an inventory holds it (has:), like a mask."""
    body = data.text("Skyrim:Quest Items")
    body = body[body.index("==Dragon Claws=="):]
    body = body[: body.index("|}")]
    items = []
    for block in templates(body, "Item Data"):
        f = template_args(block)
        name = plain(f.get("name", ""))
        addon = "{{Mod Header|Dragonborn}}" if "{{DB}}" in f.get("displayname", "") else ""
        fid = form_id(addon, f.get("id", ""))
        notes = f.get("notes", "")
        where = [plain(b) for b in re.findall(r"^\*\s*(.*)$", notes, flags=re.M) if not b.startswith("Combination")]
        combo = re.search(r"Combination:\s*(.*)$", notes, flags=re.M)
        quest = plain(f.get("quest", ""))
        text = " ".join([w.rstrip(".") + "." for w in where]
                        + ([f"Door combination: {plain(combo.group(1)).replace('&mdash;', ', ').replace('—', ', ')}."] if combo else [])
                        + ([f"Quest: {quest}."] if quest else []))
        item = {"id": slug(name), "name": name}
        if text:
            item["notes"] = text
        item["links"] = [link("Skyrim:Quest Items") + "#Dragon_Claws"]
        if fid:
            item["save"] = "has:" + fid
        items.append(item)
    return [{"id": "claws", "name": "Dragon claws", "items": items}]


# An artifact the player hands back by the end of its quest line counts once its quest is done:
# the Skeleton Key comes with Blindsighted's end and goes back to the Twilight Sepulcher.
RETURNED = {"Skyrim:Skeleton Key": "quest:TG08B:200"}


def daedric_artifacts(data: Data) -> list[dict]:
    """The Daedric Artifacts the Daedric Quests table gives as rewards, in its order (by Prince).
    One is done when an inventory holds it (has:); one that is a book also once it is read, as the
    book vanishes then (the Oghma Infinium)."""
    items = []
    for row in table_rows(data.text("Skyrim:Daedric Quests")):
        named = re.sub(r"\(part of .*?\)", "", row[0].split("||")[0])  # "(part of [[Thieves Guild]])"
        quests = [(name or t.split(":", 1)[1]).strip() for t, name in LINK.findall(named) if t.startswith("Skyrim:")]
        prince = plain(row[0].split("||")[1])
        level = row[0].split("||")[2].strip()
        reward = plain(row[2])
        for title, name in LINK.findall(row[2]):
            if not title.startswith("Skyrim:"):
                continue
            text = data.page(title)
            if not re.search(r"\|artifacttype=Daedric Artifact", text):
                continue
            name = (name or title.split(":", 1)[1]).strip()
            fid = form_id(text, template_field(text, "objectid") or "")
            notes = f"{prince}'s reward for {', '.join(quests)}, from level {level}."
            if reward != name:
                notes += f" Reward: {reward}."
            item = {"id": slug(name), "name": name, "notes": notes, "links": [link(title)]}
            if fid:
                save = "has:" + fid
                if "{{Game Book" in text:
                    save += "|read:" + fid
                if title in RETURNED:
                    save += "|" + RETURNED[title]
                item["save"] = save
            items.append(item)
    return [{"id": "artifacts", "name": "Daedric artifacts", "items": items}]


def _mark_entry(mark: str, text: str, seen: set[str]) -> dict:
    """One Shadowmark: named by its mark and the start of UESP's line (the building, mostly)."""
    notes = html.unescape(plain(text)).rstrip()
    head = re.split(r",\s|;\s|\.\s|\s*—\s*", notes, maxsplit=1)[0].rstrip(".")
    words = head.split()
    if len(words) <= 3 and words[0].lower() in ("at", "in", "on"):  # "At the left, gated end of the stream"
        head = re.split(r"\.\s|;\s", notes, maxsplit=1)[0].rstrip(".")
    base = f"{slug(mark)}-{slug(head)}"
    item_id, n = base, 1
    while item_id in seen:
        n += 1
        item_id = f"{base}-{n}"
    seen.add(item_id)
    return {"id": item_id, "name": f"{mark}: {head[:1].upper()}{head[1:]}", "notes": notes}


def shadowmarks(data: Data) -> tuple[list[dict], dict[str, list[tuple[float, float]]]]:
    """The Thieves Guild's Shadowmarks UESP lists, by city: Whiterun's and Riften's numbered marks
    (with where each sits on UESP's city map, in that image's pixels) and those off the map, then
    the table of other places. Creation Club ones are left out. Returns (sections, {entry id: the
    city-map spots of its marks}). Nothing in a save records them, so they have no save: fact."""
    title = "Skyrim:Shadowmarks (Thieves Guild)"
    url = link(title)
    text = data.text(title)
    sections, spots, seen = [], {}, set()

    def add(name: str, items: list[dict]) -> None:
        if items:
            sections.append({"id": slug(name), "name": name, "items": items})

    for name, body in re.findall(r"^==\s*([^=\n]+?)\s*==\s*\n(.*?)(?=^==[^=]|\Z)", text, flags=re.M | re.S):
        if name in ("Marks", "Bugs"):
            continue
        if name != "Other Places":  # a city with its own map
            marks = {m.group(3): (float(m.group(1)), float(m.group(2)))
                     for m in re.finditer(r"\{\{Image Mark\|(\d+)\|(\d+)\|(\d+)\|", body)}
            items, mark = [], None
            for line in body.split("\n"):
                if m := re.match(r"^\*\s*\{\{Shadowmark\|(\w+)\}\}", line):
                    mark = m.group(1)
                elif mark and (m := re.match(r"^:(\d+)\.(?:/(\d+)\.)?\s*(.*)", line)):
                    item = _mark_entry(mark, m.group(3), seen)
                    spots[item["id"]] = [marks[n] for n in m.groups()[:2] if n and n in marks]
                    items.append(item | {"links": [url]})
                elif mark and (m := re.match(r"^\*\*\s*(.*)", line)) and "{{CC" not in line:
                    items.append(_mark_entry(mark, m.group(1), seen) | {"links": [url]})
            add(name, items)
            continue
        place, mark, items = None, None, []
        for line in body.split("\n"):
            if m := re.search(r"\{\{Anchor\|([^}]+)\}\}", line):
                if place:
                    add(place, items)
                place, items = m.group(1), []
                skip = "{{CC" in line
            if m := re.search(r"\{\{Shadowmark\|(\w+)\}\}", line):
                mark = m.group(1)
            if place and not skip and (m := re.match(r"^\*\s*(.*)", line)) and "{{CC" not in line:
                items.append(_mark_entry(mark, m.group(1), seen) | {"links": [url + "#" + place.replace(" ", "_")]})
        if place:
            add(place, items)
    for s in sections:
        if s["name"] == "Raven Rock":
            s["name"] = "Raven Rock (Dragonborn)"
    return sections, spots


def black_books(data: Data) -> list[dict]:
    """Hermaeus Mora's Black Books (Dragonborn): where each is, and its quest. One is done when an
    inventory holds it or the save marks it read."""
    items = []
    for name, title in data.black_book_titles():
        text = data.page(title)
        fid = form_id(text, template_field(text, "id") or "")
        loc = plain(template_field(text, "loc") or "").lstrip("* ").strip()
        quest = plain(template_field(text, "quest") or "")
        quest = re.sub(r"\s*\(quest\)", "", quest)
        notes = " ".join(x for x in [f"{loc[:1].upper()}{loc[1:]}." if loc else "",
                                     f"Quest: {quest}." if quest else ""] if x)
        item = {"id": slug(name), "name": f"Black Book: {name}", "notes": notes, "links": [link(title)]}
        if fid:
            item["save"] = f"has:{fid}|read:{fid}"
        items.append(item)
    return [{"id": "black-books", "name": "Black Books (Dragonborn)", "items": items}]


# The quest each Elder Scroll comes with: a scroll counts once that is done too, as it may have
# been sold since (to Urag gro-Shub, or to Dexion Evicus).
SCROLL_QUESTS = {"Elder Scroll (Dragon)": "quest:DA04:100",     # Discerning the Transmundane
                 "Elder Scroll (Sun)": "quest:DLC1VQ01:200",     # Awakening: Serana carries it
                 "Elder Scroll (Blood)": "quest:DLC1VQ05:200"}   # Beyond Death


def elder_scrolls(data: Data) -> list[dict]:
    """The Elder Scrolls (one in the base game, two from Dawnguard): a section each on UESP's page,
    whose first paragraph says where it is, and an Item Data row with its form id. One is done
    when an inventory holds it or its quest is done (SCROLL_QUESTS)."""
    base, addon_items = [], []
    for heading, body in re.findall(r"^==([^=\n]+)==\s*\n(.*?)(?=^==[^=]|\Z)", data.text("Skyrim:Elder Scroll"),
                                    flags=re.M | re.S):
        blocks = templates(body, "Item Data")
        if not blocks:
            continue
        f = template_args(blocks[0])
        addon = "{{Mod Header|Dawnguard}}" if "{{DG}}" in f.get("displayname", "") else ""
        fid = form_id(addon, f.get("id", ""))
        name = heading.strip()
        about = plain(body.split("\n\n")[0])
        about = re.sub(r"^This scroll is added by the Dawnguard add-on\.\s*", "", about)
        about = re.sub(r"^It is ", "The scroll is ", about)
        about = re.sub(r"\s*\(see notes\)", "", about)
        item = {"id": slug(name), "name": name, "notes": about,
                "links": [link("Skyrim:Elder Scroll") + "#" + name.replace(" ", "_")]}
        if fid:
            item["save"] = "|".join(["has:" + fid] + ([SCROLL_QUESTS[name]] if name in SCROLL_QUESTS else []))
        (addon_items if addon else base).append(item)
    return [s for s in [{"id": "skyrim", "name": "Skyrim", "items": base},
                        {"id": "dawnguard", "name": "Dawnguard", "items": addon_items}] if s["items"]]


# Lost to the Ages (DLC1LD): each Aetherium Shard by the walkthrough section that finds it. The save
# names no stage for one shard after Arkngthamz's (stage 150 is all four, and a fact can tick only one
# entry), so those three tick by hand or once the forge is used (225), which implies all four.
SHARDS = [("arkngthamz-shard", "Aetherium Shard: Arkngthamz", "The Tonal Lock", "quest:DLC1LD:126"),
          ("deep-folk-crossing-shard", "Aetherium Shard: Deep Folk Crossing", "The Aetherium Site", None),
          ("raldbthar-shard", "Aetherium Shard: Raldbthar", "The Aetherium Mine", None),
          ("dwarven-storeroom-shard", "Aetherium Shard: Dwarven Storeroom", "The Aetherium Storage", None)]


def aetherium(data: Data) -> list[dict]:
    """The four Aetherium Shards and the Aetherium Forge, from Lost to the Ages's walkthrough: a
    shard's note is its section's first sentence if that says where, and the first one that names
    the shard and stands on its own."""
    text = data.text("Skyrim:Lost to the Ages")
    sections = dict(re.findall(r"^=+\s*([^=\n]+?)\s*=+\s*\n(.*?)(?=^=|\Z)", text, flags=re.M | re.S))
    page = link("Skyrim:Lost to the Ages")
    items = []
    for id_, name, heading, save in SHARDS:
        body = "\n".join(line for line in sections[heading].split("\n")
                         if line.strip() and not line.startswith(("[[File:", "'''''", "{{")))
        sentences = [x for x in re.split(r"(?<=[.!?])\s+", plain(body)) if x]
        start = 0 if re.search(r"\b(located|sits|lies|is in)\b", sentences[0]) else None
        found = [x for x in sentences if "Shard" in x and not re.search(r"\bit\b", x)]  # "Pick it and..." needs context
        notes = [sentences[start]] if start is not None else []
        notes += [x for x in found[:1] if x not in notes]
        item = {"id": id_, "name": name, "notes": " ".join(notes) + " Part of Lost to the Ages.",
                "links": [page + "#" + heading.replace(" ", "_")]}
        if save:
            item["save"] = save
        items.append(item)
    header = template_args(templates(text, "Quest Header")[0])
    forged = [(shown or title.split(":", 1)[-1]).strip() for title, shown in LINK.findall(header.get("Reward", ""))
              if "Aetherial" in title]
    items.append({"id": "aetherium-forge", "name": "The Aetherium Forge",
                  "notes": "In the Ruins of Bthalft, opened by the four shards. Forge one of: "
                           + ", ".join(forged) + ".",
                  "save": "quest:DLC1LD:225", "implies": [f"check:aetherium/{id_}" for id_, *_ in SHARDS],
                  "links": [page + "#The_Aetherium_Forge"]})
    return [{"id": "lost-to-the-ages", "name": "Lost to the Ages (Dawnguard)", "items": items}]


def drop_files(text: str) -> str:
    """The text without its [[File:...]] images, whose captions may hold links of their own."""
    while (start := text.find("[[File:")) != -1:
        depth, i = 0, start
        while i < len(text):
            if text.startswith("[[", i):
                depth, i = depth + 1, i + 2
            elif text.startswith("]]", i):
                depth, i = depth - 1, i + 2
                if not depth:
                    break
            else:
                i += 1
        text = text[:start] + text[i:]
    return text


HOUSE_GROUPS = [("City Houses", "city", "City houses"), ("Hearthfire Houses", "hearthfire", "Hearthfire"),
                ("Dragonborn Houses", "dragonborn", "Dragonborn")]


def houses(data: Data) -> list[dict]:
    """The houses you can own (Creation Club ones left out), a section per kind as on UESP's
    Houses page. A house's note is the first sentence of its section, the ones that say how to get
    it, and for a city house its price and housecarl from the table. No save fact: owning one isn't
    a stage of any quest the pack tracks on its own."""
    text = data.text("Skyrim:Houses")
    table = {}
    for row in table_rows(text[text.index("City Houses"):]):
        cells = [re.sub(r'^\s*style="[^"]*"\|', "", c) for c in "||".join(row).split("||")]
        table[plain(cells[1])] = (plain(cells[3]), plain(cells[2]))
    out = []
    for heading, id_, name in HOUSE_GROUPS:
        found = re.search(r"^==\s*" + heading + r"[^\n]*==\s*\n(.*?)(?=^==[^=]|\Z)", text, flags=re.M | re.S)
        part = found.group(1) if found else ""
        items = []
        for house, body in re.findall(r"^===\s*([^=\n]+?)\s*===\s*\n(.*?)(?=^===|\Z)", part, flags=re.M | re.S):
            prose = "\n".join(line for line in drop_files(body).split("\n")
                              if not line.startswith(("{|", "|-", "|}", "| {{Skyrim:")) and line.strip("| "))
            prose = re.sub(r"^\|?\s*(\{\{\{style1\}\}\}\s*\|)?\s*", "", prose, flags=re.M)
            sentences = [x for x in re.split(r"(?<=[.!?])\s+", plain(prose)) if x]
            notes = sentences[:1] + [x for x in sentences[1:] if re.search(
                r"purchase|available after|awarded to you|can be bought", x)]
            if house in table:
                cost, carl = table[house]
                notes.append(f"Price: {cost} gold. Housecarl: {carl}.")
            items.append({"id": slug(house), "name": house, "notes": " ".join(notes),
                          "links": [link(f"Skyrim:{house}")]})
        if items:
            out.append({"id": id_, "name": name, "items": items})
    return out


def treasure_map_rows(data: Data) -> list[dict]:
    """The Treasure Maps table: each map's form id, page, add-on and the area its chest is in."""
    body = data.text("Skyrim:Treasure Maps")
    body = body[body.index("{|"): body.index("|}")]
    rows = []
    for chunk in re.split(r"\n\|-[^\n]*", body)[1:]:
        fid = re.search(r"\{\{ID\|([0-9A-Fa-fx]{8})\}\}", chunk)
        title = re.search(r"\[\[(Skyrim:[^|\]]*Treasure Map[^|\]]*)\|", chunk)
        if not (fid and title):
            continue
        cells = [c[1:].strip() for c in chunk.strip().split("\n") if c.startswith("|")]
        chest = re.sub(r"\{\{Map Link[^}]*\}\}|\(map:[^)]*\)", "", cells[-1])
        rows.append({"id": fid.group(1), "title": title.group(1), "addon": "{{DB}}" in chunk,
                     "chest": plain(chest).replace(" (Dragonborn)", "").strip(" ,"),
                     "map": plain(re.sub(r"\{\{Map Link[^}]*\}\}", "", cells[-2])).replace(" (Dragonborn)", "").strip()})
    return rows


def treasure_maps(data: Data) -> list[dict]:
    """Treasure maps: where each map is, the area its chest is in, and UESP's directions to it.
    Opening a chest isn't something a save shows, so they're ticked by hand."""
    base, addon = [], []
    for row in treasure_map_rows(data):
        text = data.page(row["title"])
        name = row["title"].split(":", 1)[1]
        loc = plain(template_field(text, "loc") or "").lstrip("* ").strip() or row["map"]
        steps = re.search(r"==\s*Explicit Instructions\s*==(.*?)(?=\n==|\Z)", text, flags=re.S)
        steps = [plain(b) for b in re.findall(r"^\*(?!\*)\s*(.*)$", steps.group(1), flags=re.M)] if steps else []
        notes = " ".join([f"Map: {loc[:1].upper()}{loc[1:].rstrip('.')}." if loc else "",
                          f"Chest: {row['chest']}." if row["chest"] else ""] + [x.rstrip(".") + "." for x in steps if x])
        (addon if row["addon"] else base).append({"id": slug(name), "name": name, "notes": notes.strip(),
                                                  "links": [link(row["title"])]})
    return [s for s in [{"id": "skyrim", "name": "Skyrim", "items": base},
                        {"id": "dragonborn", "name": "Dragonborn", "items": addon}] if s["items"]]


def standing_stones(data: Data) -> list[dict]:
    stones13 = []
    for row in table_rows(data.text("Skyrim:Standing Stones")):
        title = LINK.search(row[1]).group(1).strip()
        stones13.append({"id": slug(title.split(":", 1)[1]), "name": title.split(":", 1)[1],
                         "notes": re.sub(r"\.+$", ".", plain(re.sub(r"\s*<br\s*/?>\s*", ". ", row[-1]))),
                         "links": [link(title)]})
    if len(stones13) != 13:
        raise SystemExit(f"expected 13 Standing Stones, found {len(stones13)}")
    allmaker = []
    table = re.search(r"\{\|.*?\n\|\}", data.text("Skyrim:All-Maker Stones"), flags=re.S).group(0)
    for chunk in re.split(r"\n\|-[^\n]*", table)[1:]:
        lines = chunk.strip().split("\n")
        if not lines[0].startswith("![["):
            continue
        m = LINK.search(lines[0])
        name = plain(m.group(0))
        allmaker.append({"id": slug(name), "name": name, "notes": plain(lines[1][1:]),
                         "links": [link(m.group(1))]})
    return [{"id": "standing-stones", "name": "Standing Stones", "items": stones13},
            {"id": "all-maker-stones", "name": "All-Maker Stones (Dragonborn)", "items": allmaker}]


def achievements(data: Data, quest_keys: dict[str, str]) -> list[dict]:
    """Skyrim:Achievements' table, in its order, as Steam achievements. Special Edition's Steam API
    names are NEW_ACHIEVEMENT_<n>_0, numbered in the game's own order, which is the table's: the
    n-th row is NEW_ACHIEVEMENT_<n>_0 (docs/research/skyrim-sources.md says how that was checked).
    Ids are the API names slugged, as tools/import_steam_achievements.py makes them, so a later
    import from Steam's schema keeps the same item keys. An achievement for completing a quest
    implies that quest's entry (quest_keys: UESP link -> item key)."""
    text = data.text("Skyrim:Achievements")
    rows = []  # (group, name, description): the base game's table has a Group column, an add-on's
    for m in re.finditer(r"\{\|.*?\n\|\}", text, flags=re.S):  # table is under its heading
        heading = re.findall(r"^==([^=].*?)==\s*$", text[:m.start()], flags=re.M)
        addon = plain(heading[-1]) if heading else "Other"
        grouped = "!Group" in m.group(0)
        for row in table_rows(m.group(0)):
            if not LINK.search(row[-2]):
                continue  # the PlayStation-only Platinum Trophy
            rows.append((row[-3] if grouped else addon, row[-2], row[-1]))
    if len(rows) != 75:
        raise SystemExit(f"expected 75 achievements, found {len(rows)}")
    sections: dict[str, list[dict]] = {}
    for n, (group, name, desc) in enumerate(rows, 1):
        api = f"NEW_ACHIEVEMENT_{n}_0"
        item = {"id": slug(api), "name": plain(name), "steam": api}
        if notes := plain(desc):
            item["notes"] = notes
        if m := re.fullmatch(r"Complete \[\[([^\]|]+)(?:\|[^\]]*)?\]\]\.?", desc.strip()):
            if key := quest_keys.get(link(m.group(1))):
                item["implies"] = [key]
        sections.setdefault(plain(group) or "Other", []).append(item)
    return [{"id": slug(g), "name": g, "items": items} for g, items in sections.items()]


def write(path: Path, header: str, checklist: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(checklist, sort_keys=False, allow_unicode=True, width=1000)
    path.write_text(header + LICENCE + body, encoding="utf-8")


def revs(data: Data, titles: list[str]) -> str:
    return ", ".join(f"{t} (rev {data.revs.get(t, '?')})" for t in titles)


def main(argv: list[str]) -> None:
    if len(argv) == 2 and argv[0] == "--fetch":
        fetch(Path(argv[1]))
        return
    if len(argv) != 2:
        raise SystemExit(__doc__)
    data = Data(Path(argv[0]))
    out = Path(argv[1]) / "skyrim" / "main" / "checklists"

    sections, _ = skill_books(data)
    n = sum(len(s["items"]) for s in sections)
    write(out / "skill-books.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's Skyrim:Skill Books "
          f"(rev {data.revs['Skyrim:Skill Books']}) and each book's page.\n",
          {"name": "Skill books", "group": "Books", "order": 10, "markers": "skill_books", "sections": sections})

    mask_sections, mask_titles = masks(data)
    write(out / "dragon-priest-masks.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's Skyrim:Armor Artifacts "
          f"(rev {data.revs['Skyrim:Armor Artifacts']}) and each mask's page.\n",
          {"name": "Dragon Priest masks", "group": "Collectibles", "order": 20, "markers": "dragon_priest_masks",
           "sections": mask_sections})

    stone_items = stones(data)
    write(out / "stones-of-barenziah.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:No Stone Unturned'])}.\n",
          {"name": "Stones of Barenziah", "group": "Collectibles", "order": 30, "markers": "stones_of_barenziah",
           "sections": [{"id": "stones", "name": "Unusual Gems", "items": stone_items}]})
    wall_sections = word_walls(data)
    write(out / "word-walls.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Dragon Shouts'])}, "
          f"each shout's page and each word wall's place.\n",
          {"name": "Word walls", "group": "Places", "order": 40, "markers": "word_walls", "sections": wall_sections})
    stone_sections = standing_stones(data)
    write(out / "standing-stones.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's "
          f"{revs(data, ['Skyrim:Standing Stones', 'Skyrim:All-Maker Stones'])}.\n",
          {"name": "Standing Stones", "group": "Places", "order": 50, "markers": "standing_stones",
           "sections": stone_sections})
    for index, (checklist, name, order, category) in PLACE_LISTS.items():
        write(out / f"{checklist}.yaml",
              f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, [index])} and each place's page.\n",
              {"name": name, "group": "Places", "order": order, "markers": category,
               "sections": dwarven_ruins(data, index)})
    claws = dragon_claws(data)
    write(out / "dragon-claws.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Quest Items'])}.\n",
          {"name": "Dragon claws", "group": "Collectibles", "order": 25, "markers": "dragon_claws", "sections": claws})
    print(f"wrote {len(claws[0]['items'])} dragon claws")

    artifacts = daedric_artifacts(data)
    write(out / "daedric-artifacts.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's Skyrim:Daedric Quests "
          f"(rev {data.revs['Skyrim:Daedric Quests']}) and each artifact's page.\n",
          {"name": "Daedric artifacts", "group": "Collectibles", "order": 35, "markers": "daedric_artifacts",
           "sections": artifacts})
    print(f"wrote {len(artifacts[0]['items'])} Daedric artifacts")

    books = black_books(data)
    write(out / "black-books.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's Skyrim:Black Book (book) "
          f"(rev {data.revs['Skyrim:Black Book (book)']}) and each book's page.\n",
          {"name": "Black Books", "group": "Books", "order": 15, "markers": "black_books", "sections": books})
    print(f"wrote {len(books[0]['items'])} Black Books")

    scrolls = elder_scrolls(data)
    write(out / "elder-scrolls.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Elder Scroll'])}.\n",
          {"name": "Elder Scrolls", "group": "Collectibles", "order": 37, "markers": "elder_scrolls",
           "sections": scrolls})
    print(f"wrote {sum(len(s['items']) for s in scrolls)} Elder Scrolls")

    shards = aetherium(data)
    write(out / "aetherium.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Lost to the Ages'])}.\n",
          {"name": "Aetherium shards", "group": "Collectibles", "order": 38, "markers": "aetherium",
           "sections": shards})
    print(f"wrote {len(shards[0]['items'])} Aetherium entries")

    homes = houses(data)
    write(out / "houses.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Houses'])}.\n",
          {"name": "Houses", "group": "Places", "order": 70, "markers": "houses", "sections": homes})
    print(f"wrote {sum(len(s['items']) for s in homes)} houses")

    shrines = divine_shrines(data)
    write(out / "shrines.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Shrines'])}.\n",
          {"name": "Shrines of the Divines", "group": "Places", "order": 74, "markers": "divine_shrines",
           "sections": shrines})
    mounds = dragon_mounds(data)
    write(out / "dragon-mounds.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Dragon Mounds'])}.\n",
          {"name": "Dragon mounds", "group": "Places", "order": 75, "markers": "dragon_mounds", "sections": mounds})
    print(f"wrote {sum(len(x['items']) for x in shrines)} shrines, {sum(len(x['items']) for x in mounds)} dragon mounds")

    taverns = inns(data)
    write(out / "inns.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Inns'])}.\n",
          {"name": "Inns", "group": "Places", "order": 76, "markers": "inns", "sections": taverns})
    print(f"wrote {sum(len(x['items']) for x in taverns)} inns")

    maps = treasure_maps(data)
    write(out / "treasure-maps.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's Skyrim:Treasure Maps "
          f"(rev {data.revs['Skyrim:Treasure Maps']}) and each map's page.\n",
          {"name": "Treasure maps", "group": "Collectibles", "order": 45, "markers": "treasure_maps",
           "sections": maps})
    print(f"wrote {sum(len(s['items']) for s in maps)} treasure maps")

    marks, _ = shadowmarks(data)
    write(out / "shadowmarks.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's "
          f"{revs(data, ['Skyrim:Shadowmarks (Thieves Guild)'])}.\n",
          {"name": "Shadowmarks", "group": "Places", "order": 65, "markers": "shadowmarks", "sections": marks})
    print(f"wrote {sum(len(s['items']) for s in marks)} Shadowmarks in {len(marks)} places")
    crimson = crimson_nirnroot(data)
    write(out / "crimson-nirnroot.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Crimson Nirnroot'])}.\n"
          f"# Every plant grows in Blackreach, which has no map here; A Return to Your Roots needs 30.\n",
          {"name": "Crimson Nirnroot", "group": "Ingredients", "order": 70, "sections": crimson})
    print(f"wrote {sum(len(s['items']) for s in crimson)} Crimson Nirnroot plants")
    print(f"wrote {sum(len(s['items']) for s in wall_sections)} word walls, "
          f"{sum(len(s['items']) for s in stone_sections)} standing stones, "
          f"and the places in {', '.join(name for _, name, _, _ in PLACE_LISTS.values())}")
    others = {t for line in QUESTLINES if line[0] != "side-quests"
              for _, titles in quest_sections(data, line) for t in titles}
    built = [(line, quests(data, line, others if line[0] == "side-quests" else set())[0])
             for line in QUESTLINES]
    # Some quests are one quest in the game: every fort siege is CWFortSiegeFort, and each side of
    # the civil war has the same missions. A save can't say which of them was done, so leave
    # those to tick by hand.
    items = [i for _, sections in built for s in sections for i in s["items"]]
    uses = Counter(i.get("save") for i in items)
    for i in items:
        if i.get("save") and uses[i["save"]] > 1:
            del i["save"]
    total, unlinked = len(items), sum(1 for i in items if "save" not in i)
    for order, ((cid, name, page, _), sections) in enumerate(built):
        write(out / f"quests-{cid}.yaml",
              f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, [page])} and each quest's page.\n",
              {"name": name, "group": "Quests", "order": 100 + order,
               "markers": "quests_" + cid.replace("-", "_"), "sections": sections})
    quest_keys = {i["links"][0]: f"check:quests-{cid}/{i['id']}"
                  for (cid, _, _, _), sections in built for s in sections for i in s["items"]}
    ach = achievements(data, quest_keys)
    write(out / "achievements.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, ['Skyrim:Achievements'])}; the\n"
          f"# Steam API names follow the table's order (see the importer). Achievement names belong to Bethesda.\n",
          {"name": "Achievements", "group": "Achievements", "order": 90, "sections": ach})
    print(f"wrote {sum(len(s['items']) for s in ach)} achievements "
          f"({sum(1 for s in ach for i in s['items'] if 'implies' in i)} imply a quest)")
    print(f"wrote {total} quests ({unlinked} not ticked from saves: no finishing stage, or shared)")

    # Written last: an item another list already ticks from (a mask, an artifact) keeps no save here.
    taken = {alt for f in out.glob("*.yaml") if f.name != "unique-weapons-and-armour.yaml"
             for s in (yaml.safe_load(f.read_text(encoding="utf-8")).get("sections") or [])
             for i in s["items"] for alt in (i.get("save") or "").split("|") if alt}
    unique = unique_items(data, taken)
    write(out / "unique-weapons-and-armour.yaml",
          f"# Generated by tools/import_skyrim_uesp.py from UESP's {revs(data, UNIQUE_LISTS)} and each item's page.\n",
          {"name": "Unique weapons and armour", "group": "Collectibles", "order": 38, "markers": "unique_items",
           "sections": unique})
    print(f"wrote {sum(len(s['items']) for s in unique)} unique weapons and armour")
    print(f"wrote {n} skill books, {sum(len(s['items']) for s in mask_sections)} masks "
          f"({len(mask_titles)} pages), {len(stone_items)} stones to {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
