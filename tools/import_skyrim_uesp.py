"""Build the Skyrim Special Edition checklists from UESP (the Unofficial Elder Scrolls Pages).

Usage:
    uv run python tools/import_skyrim_uesp.py --fetch /tmp/uesp   # downloads about 390 pages, one a second
    uv run python tools/import_skyrim_uesp.py /tmp/uesp packs

Writes packs/skyrim/main/checklists/{skill-books,dragon-priest-masks,stones-of-barenziah}.yaml:
  - skill books: the 90 books listed on Skyrim:Skill Books, each with its skill and where its
    copies are, from the book's own page (Game Book template, loc=);
  - Dragon Priest masks: the masks on Skyrim:Armor Artifacts, with the first sentence of each
    mask's page, which says where it is;
  - Stones of Barenziah: the 24 Unusual Gems in the table on Skyrim:No Stone Unturned.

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
    titles = [t for t in dict.fromkeys(titles) if not (out / "pages" / file_name(t)).exists()]
    for title in titles:
        fetch_page(title, out / "pages" / file_name(title))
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
    m = re.search(rf"^\|{field}=(.*?)(?=^\||^\}}\}})", text, flags=re.M | re.S)
    return m.group(1).strip() if m else None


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
          {"name": "Skill books", "group": "Books", "order": 10, "sections": sections})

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
              {"name": name, "group": "Quests", "order": 100 + order, "sections": sections})
    print(f"wrote {total} quests ({unlinked} not ticked from saves: no finishing stage, or shared)")
    print(f"wrote {n} skill books, {sum(len(s['items']) for s in mask_sections)} masks "
          f"({len(mask_titles)} pages), {len(stone_items)} stones to {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
