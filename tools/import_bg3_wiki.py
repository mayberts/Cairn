"""Build the Baldur's Gate 3 checklists from the Baldur's Gate 3 Wiki (bg3.wiki).

Usage:
    uv run python tools/import_bg3_wiki.py --fetch /tmp/bg3          # saves each page's HTML, slowly
    uv run python tools/import_bg3_wiki.py /tmp/bg3 packs            # writes packs/bg3/main/checklists/
    uv run python tools/import_bg3_wiki.py /tmp/bg3 packs --schema schema.json   # also adds `steam:`

The wiki's robots.txt disallows /w/api.php and every ?action= URL, so this reads only the
rendered pages (/wiki/<Page>), one request every few seconds, as a person's browser would.

The wiki's tables carry no Steam API names, so the achievements are ticked by hand until you
give --schema: Steam's GetSchemaForGame for app 1086940, which needs your own Steam API key:
    curl -s 'https://api.steampowered.com/ISteamUserStats/GetSchemaForGame/v2/?appid=1086940&l=english&key=<YOUR_KEY>' > schema.json
Each achievement is matched to the schema by its display name; one that doesn't match stops the run.

bg3.wiki text is licensed CC BY-SA 4.0 or CC BY-NC-SA 4.0 (https://bg3.wiki/wiki/bg3wiki:Copyrights),
and some content is Larian's or Wizards of the Coast's. The generated files are adapted from the
wiki's text and shared under the same licences: see docs/research/bg3-sources.md.
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

import yaml

WIKI = "https://bg3.wiki/wiki/"
PAGES = ["Achievements"]
DELAY = 3  # seconds between requests
USER_AGENT = "Cairn pack importer (self-hosted progress tracker)"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def link(page: str) -> str:
    return WIKI + quote(page.strip().replace(" ", "_"), safe="_(),'!.:")


def file_name(page: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", page) + ".html"


def fetch(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for n, page in enumerate(PAGES):
        if n:
            time.sleep(DELAY)
        req = urllib.request.Request(link(page), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            (out / file_name(page)).write_bytes(r.read())
    print(f"fetched {len(PAGES)} pages into {out}")


def text_of(cell: str) -> str:
    """A table cell's HTML as one line of plain text, without footnote marks like [1]."""
    s = re.sub(r"<sup\b[^>]*>.*?</sup>", "", cell, flags=re.S)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", s)).strip()


def revision(page_html: str) -> str:
    m = re.search(r'"wgRevisionId":(\d+)', page_html)
    return m.group(1) if m else "unknown"


def achievements(page_html: str) -> list[dict]:
    """[{name, notes, hidden}] from the Achievements page's table (Icon, Name, Description, Hidden)."""
    table = re.search(r'<table class="wikitable[^"]*">.*?</table>', page_html, flags=re.S)
    if not table:
        raise SystemExit("Achievements: no table found: has the page changed?")
    out = []
    for row in re.findall(r"<tr>(.*?)</tr>", table.group(0), flags=re.S)[1:]:
        cells = re.findall(r"<td>(.*?)</td>", row, flags=re.S)
        if len(cells) != 4:
            raise SystemExit(f"Achievements: a row has {len(cells)} cells, not 4: {row[:120]!r}")
        # "Yes (GOG)" is hidden on GOG only; Steam shows it
        out.append({"name": text_of(cells[1]), "notes": text_of(cells[2]), "hidden": text_of(cells[3]) == "Yes"})
    return out


def steam_names(schema: dict) -> dict[str, str]:
    """display name -> API name from a GetSchemaForGame response."""
    return {a["displayName"].strip(): a["name"] for a in schema["game"]["availableGameStats"]["achievements"]}


def achievements_checklist(page_html: str, schema: dict | None = None) -> dict:
    api = steam_names(schema) if schema else {}
    items = []
    for a in achievements(page_html):
        item = {"id": slug(a["name"]), "name": a["name"]}
        if schema:
            if a["name"] not in api:
                raise SystemExit(f"{a['name']!r} is not in the Steam schema; names there: {sorted(api)}")
            item["steam"] = api[a["name"]]
        if a["hidden"]:
            item["secret"] = True  # a hidden achievement's name and notes stay hidden until it's done
        item["notes"] = a["notes"]
        item["links"] = [link("Achievements") + "#" + a["name"].replace(" ", "_")]
        items.append(item)
    return {"name": "Achievements", "group": "Achievements", "order": 90,
            "sections": [{"id": "steam", "name": "Steam achievements", "items": items}]}


def write(path: Path, header: str, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")


def licence_header(pages: dict[str, str]) -> str:
    revs = ", ".join(f"{p} (rev {revision(h)})" for p, h in pages.items())
    return (f"# Generated by tools/import_bg3_wiki.py from the Baldur's Gate 3 Wiki's {revs}.\n"
            "# Adapted from bg3.wiki (https://bg3.wiki/), licensed CC BY-SA 4.0 or CC BY-NC-SA 4.0\n"
            "# (https://bg3.wiki/wiki/bg3wiki:Copyrights), and shared under the same licences.\n"
            "# Each entry links to the wiki page it came from. Re-running the importer overwrites this file.\n")


def main(argv: list[str]) -> None:
    if argv[:1] == ["--fetch"] and len(argv) == 2:
        return fetch(Path(argv[1]))
    schema = None
    if "--schema" in argv:
        i = argv.index("--schema")
        schema = json.loads(Path(argv[i + 1]).read_text(encoding="utf-8"))
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 2:
        raise SystemExit(__doc__)
    src, packs = Path(argv[0]), Path(argv[1])
    pages = {}
    for page in PAGES:
        path = src / file_name(page)
        if not path.exists():
            raise SystemExit(f"missing {path}: run --fetch first")
        pages[page] = path.read_text(encoding="utf-8")
    out = packs / "bg3" / "main" / "checklists"
    checklist = achievements_checklist(pages["Achievements"], schema)
    write(out / "achievements.yaml", licence_header({"Achievements": pages["Achievements"]}), checklist)
    items = checklist["sections"][0]["items"]
    print(f"wrote {len(items)} achievements ({sum(1 for i in items if i.get('secret'))} hidden)"
          f"{' with Steam names' if schema else ''} to {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
