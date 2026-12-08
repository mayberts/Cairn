"""Build the Skyrim Special Edition checklists from UESP (the Unofficial Elder Scrolls Pages).

Usage:
    uv run python tools/import_skyrim_uesp.py --fetch /tmp/uesp   # downloads about 110 pages, one a second
    uv run python tools/import_skyrim_uesp.py /tmp/uesp packs

Writes packs/skyrim/main/checklists/{skill-books,dragon-priest-masks,stones-of-barenziah}.yaml:
  - skill books: the 90 books listed on Skyrim:Skill Books, each with its skill and where its
    copies are, from the book's own page (Game Book template, loc=);
  - Dragon Priest masks: the masks on Skyrim:Armor Artifacts, with the first sentence of each
    mask's page, which says where it is;
  - Stones of Barenziah: the 24 Unusual Gems in the table on Skyrim:No Stone Unturned.

Each entry also gets its save link (the `skyrim` save format, cairn/saves.py), from the form ids
UESP gives: a skill book is "read:<book>" (either copy where a book has two ids), a mask is
"has:<armor>" (any of its versions: Miraak has six), and a stone is "taken:<reference>", the
placed gem itself, since all 24 share one item.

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
from pathlib import Path

import yaml

API = "https://en.uesp.net/w/api.php"
WIKI = "https://en.uesp.net/wiki/"
INDEXES = ["Skyrim:Skill Books", "Skyrim:Armor Artifacts", "Skyrim:No Stone Unturned"]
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
    print(f"wrote {n} skill books, {sum(len(s['items']) for s in mask_sections)} masks "
          f"({len(mask_titles)} pages), {len(stone_items)} stones to {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
