"""Build the Stardew Valley checklists from the Stardew Valley Wiki.

Usage:
    for p in Bundles Artifacts Minerals Fish Cooking Crafting; do
      curl -s "https://stardewvalleywiki.com/mediawiki/api.php?action=parse&page=$p&prop=wikitext|revid&format=json" > /tmp/sdv/$p.json
    done
    uv run python tools/import_stardew.py /tmp/sdv packs   # with /tmp/sdv/objects.json, below

Writes packs/stardew/main/checklists/{bundles,museum,fish,cooking,crafting}.yaml.

Save links (cairn/saves.py, format "stardew") need the game's object ids. They
come from the last wiki revision of Modding:Objects that lists them (130790):
    curl -s "https://stardewvalleywiki.com/mediawiki/api.php?action=query&revids=130790&prop=revisions&rvprop=content&rvslots=main&format=json" > /tmp/sdv/objects.json
To add or refresh only the save links in the committed files:
    uv run python tools/import_stardew.py --link /tmp/sdv/objects.json packs

Stardew Valley Wiki text is licensed CC BY-NC-SA 3.0
(https://creativecommons.org/licenses/by-nc-sa/3.0/). The generated files are
adapted from it and shared under the same licence: see
docs/research/stardew-sources.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

WIKI = "https://stardewvalleywiki.com/"
LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def link(page: str) -> str:
    return WIKI + quote(page.strip().replace(" ", "_"), safe="_(),'!.:")


def plain(cell: str) -> str:
    """Wikitext cell -> short readable text."""
    s = re.sub(r"<!--.*?-->", "", cell, flags=re.S)
    s = re.sub(r"<br\s*/?>", ", ", s)
    s = re.sub(r"\[\[File:[^\]]*\]\]", "", s)
    # {{Season|Spring}} / {{Name|Coal|1}} / {{Price|50}} -> first argument
    for _ in range(3):
        s = re.sub(r"\{\{[^{}|]*\|([^{}|]*)(?:\|[^{}]*)?\}\}", r"\1", s)
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = LINK.sub(lambda m: (m.group(2) or m.group(1)).strip(), s)
    s = re.sub(r"<[^>]+>|'''|''|style=\"[^\"]*\"\s*\|?|colspan=\"?\d+\"?\s*\|?|class=\"[^\"]*\"\s*\|?|rowspan=\"?\d+\"?\s*\|?", "", s)
    s = re.sub(r"\s*,\s*(,\s*)+", ", ", re.sub(r"\s+", " ", s)).strip(" ,|")
    return s


def load(src: Path, page: str) -> tuple[str, int]:
    data = json.loads((src / f"{page}.json").read_text(encoding="utf-8"))["parse"]
    return data["wikitext"]["*"], data.get("revid", "unknown")


def sections(text: str, level: int) -> list[tuple[str, str]]:
    """[(heading, body)] for headings of exactly `level` equals signs."""
    marker = "=" * level
    parts = re.split(rf"^{marker}([^=].*?){marker}\s*$", text, flags=re.M)
    return [(re.sub(r"\[\[|\]\]|''", "", parts[i]).strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def table_rows(body: str) -> list[list[str]]:
    """Data rows of the wikitables in `body`, as lists of raw cells."""
    rows = []
    for table in re.findall(r"\{\|(.*?)\n\|\}", body, flags=re.S):
        for chunk in re.split(r"\n\|-[^\n]*", table)[1:]:
            cells, current = [], None
            for line in chunk.splitlines():
                if line.startswith("|") and not line.startswith("|}"):
                    if current is not None:
                        cells.append(current)
                    current = line[1:]
                elif line.startswith("!"):
                    current = None
                elif current is not None:
                    current += "\n" + line
            if current is not None:
                cells.append(current)
            if cells:
                rows.append(cells)
    return rows


def row_item(cells: list[str]) -> tuple[str, int] | None:
    """The row's item: the first cell that is a plain [[Page]] link, and its index."""
    for i, cell in enumerate(cells):
        m = re.fullmatch(r"\s*(?:style=\"[^\"]*\"\s*\|)?\s*\[\[([^\]|#]+)(?:\|[^\]]+)?\]\](?:\s*\(\d+\))?\s*", cell)
        if m and not m.group(1).startswith("File:"):
            return m.group(1).strip(), i
    return None


def header_index(body: str) -> list[str]:
    """Lower-cased column names of the first table in `body`, from its first
    header row; a colspan header fills as many columns as it spans."""
    start = body.find("{|")
    heads: list[str] = []
    for line in body[start:].splitlines()[1:] if start >= 0 else []:
        if line.startswith("|-") and heads:
            break
        if line.startswith("!"):
            span = re.search(r'colspan="?(\d+)', line.split("|")[0] if "|" in line else "")
            name = plain(re.sub(r"^!(?:[^|\n]*\|)?\s*", "", line)).lower()
            heads.extend([name] * (int(span.group(1)) if span else 1))
        elif line.startswith("|") and heads:
            break
    return heads


def items_from_tables(body: str, note_columns: dict[str, str] | None = None) -> list[dict]:
    heads = header_index(body)
    out, seen = [], set()
    for cells in table_rows(body):
        found = row_item(cells)
        if not found:
            continue
        name, _ = found
        if name in seen:
            continue
        seen.add(name)
        item = {"id": slug(name), "name": name}
        notes = []
        for label, column in (note_columns or {}).items():
            if column in heads and heads.index(column) < len(cells):
                value = plain(cells[heads.index(column)])
                if value:
                    notes.append(f"{label}: {value}")
        if notes:
            item["notes"] = ". ".join(notes) + "."
        item["links"] = [link(name)]
        out.append(item)
    return out


def bundles(text: str) -> list[dict]:
    std = text[text.index("==Standard Bundles=="):text.index("==Remixed Bundles==")]
    out = []
    for room, body in sections(std, 3):
        for m in re.finditer(r'!\s*id="([^"]+)"[^\n]*\n(.*?)(?=\n\{\||\n!\s*id=|\Z)', body, flags=re.S):
            bundle, block = m.group(1).strip(), m.group(2)
            block = block.split("Reward:")[0]
            names = re.findall(r"\{\{Name\|([^}|]+)(?:\|([^}|]+))?[^}]*\}\}", block)
            gold = re.findall(r"\{\{Price\|([\d,]+)\}\}", block) if not names else []
            slots = block.count("Bundle Slot.png")
            items = []
            for name, qty in names:
                label = f"{name.strip()} ×{qty.strip()}" if qty and qty.strip().isdigit() and qty.strip() != "1" else name.strip()
                base = slug(f"{bundle}-{name}")
                n = sum(1 for i in items if re.fullmatch(rf"{re.escape(base)}(-\d+)?", i["id"]))
                items.append({"id": base if not n else f"{base}-{n + 1}", "name": label, "links": [link(name)]})
            for amount in gold:
                items.append({"id": slug(f"{bundle}-{amount}g"), "name": f"{amount}g"})
            if not items:
                continue
            name = f"{room}: {bundle}"
            if slots and slots < len(items):
                name += f" (any {slots} of {len(items)})"
            out.append({"id": slug(bundle), "name": name, "items": items})
    return out


def cooking(text: str) -> list[dict]:
    names = re.findall(r"\{\{:([^|}]+)\|RecipeRow\}\}", text)
    return [{"id": slug(n), "name": n.strip(), "links": [link(n)]} for n in dict.fromkeys(names)]


# ---- save links ----

# Names the object table spells differently, or shares between two objects.
OBJECT_NAMES = {
    "stone": "390",
    "strange doll (green)": "126",
    "strange doll (yellow)": "127",
    "egg": "176",
    "brown egg": "180",
    "large egg": "174",
    "large brown egg": "182",
    "goat milk": "436",
    "large goat milk": "438",
}
# Crafting recipes whose save name differs from the wiki's.
RECIPE_NAMES = {"Wild Seeds (Sp)": "Spring Seeds", "Wild Seeds (Su)": "Summer Seeds",
                "Wild Seeds (Fa)": "Fall Seeds", "Wild Seeds (Wi)": "Winter Seeds"}


def object_ids(path: Path) -> dict[str, str]:
    """Lower-cased object name -> id, from the Modding:Objects revision's ObjectInformation listing.
    Where two objects share a name the lower id wins, unless OBJECT_NAMES says otherwise."""
    page = next(iter(json.loads(path.read_text(encoding="utf-8"))["query"]["pages"].values()))
    text = page["revisions"][0]["slots"]["main"]["*"]
    ids: dict[str, str] = {}
    for num, info in re.findall(r'^\s*"(\d+)":\s*"([^"]*)"', text, flags=re.M):
        ids.setdefault(info.split("/")[0].lower(), num)
    ids.update(OBJECT_NAMES)
    return ids


def norm(name: str) -> str:
    """The same loose comparison as cairn.saves.stardew_norm."""
    n = re.sub(r"[^a-z0-9]", "", name.lower())
    return "g" + n[:-1] if re.fullmatch(r"\d+g", n) else n


def bundle_name(section: str) -> str:
    """'Crafts Room: Spring Foraging Bundle (any 5 of 9)' -> 'springforaging'; 'Vault: g2500 Bundle' -> 'g2500'."""
    name = re.sub(r"\s*\(any \d+ of \d+\)$", "", section.split(": ", 1)[-1])
    return norm(re.sub(r"\s*Bundle$", "", name))


def save_fact(file: str, section: dict, item: dict, ids: dict[str, str]) -> str | None:
    name = re.sub(r"\s*×\d+$", "", item["name"]).strip()
    if file == "crafting":
        return f"crafted:{norm(RECIPE_NAMES.get(name, name))}"
    if file == "bundles":
        if re.fullmatch(r"\d+g", name):
            return f"bundle:{bundle_name(section['name'])}:-1"
        obj = ids.get(name.lower())
        return obj and f"bundle:{bundle_name(section['name'])}:{obj}"
    prefix = {"fish": "fish", "museum": "museum", "cooking": "cooked"}.get(file)
    obj = ids.get(name.lower())
    return prefix and obj and f"{prefix}:{obj}"


def add_save_links(file: str, body: dict, ids: dict[str, str]) -> None:
    """Sets each item's save: fact; items with no known id, or whose fact an
    earlier item already has, are left unlinked (and listed)."""
    seen, missing = set(), []
    for section in body["sections"]:
        for item in section["items"]:
            item.pop("save", None)
            fact = save_fact(file, section, item, ids)
            if fact and file == "bundles" and fact in seen:  # the same ingredient twice: Wood ×99, Wood ×99
                fact = f"{fact}#{sum(1 for f in seen if f == fact or f.startswith(fact + '#')) + 1}"
            if fact and fact not in seen:
                seen.add(fact)
                # save: goes after the name, as in the other packs
                ordered = {"id": item["id"], "name": item["name"], "save": fact}
                ordered.update((k, v) for k, v in item.items() if k not in ordered)
                item.clear()
                item.update(ordered)
            else:
                missing.append(item["name"])
    if missing:
        print(f"  {file}: no save link for {', '.join(missing)}")


LINKED = ("bundles", "museum", "fish", "cooking", "crafting")
OBJECT_IDS: dict[str, str] = {}  # set by main() from the objects file


def write(path: Path, page: str, revid, body: dict) -> int:
    if path.stem in LINKED and OBJECT_IDS:
        add_save_links(path.stem, body, OBJECT_IDS)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f"# Generated by tools/import_stardew.py from the Stardew Valley Wiki page(s) {page},\n"
        f"# revision {revid}: {WIKI}\n"
        "# Adapted from the wiki and shared under the same licence, CC BY-NC-SA 3.0\n"
        "# (https://creativecommons.org/licenses/by-nc-sa/3.0/). Re-running the importer overwrites this file.\n"
    )
    path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    n = sum(len(s["items"]) for s in body["sections"])
    print(f"  {path.name}: {n} entries in {len(body['sections'])} sections")
    return n


def relink(objects: Path, packs: Path) -> None:
    """Adds save links to the committed checklists, keeping their header."""
    ids = object_ids(objects)
    for name in LINKED:
        path = packs / "stardew" / "main" / "checklists" / f"{name}.yaml"
        text = path.read_text(encoding="utf-8")
        header = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
        body = yaml.safe_load(text)
        add_save_links(name, body, ids)
        path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")


def main(src: Path, packs: Path) -> None:
    out = packs / "stardew" / "main" / "checklists"
    if (src / "objects.json").exists():
        OBJECT_IDS.update(object_ids(src / "objects.json"))

    text, rev = load(src, "Bundles")
    write(out / "bundles.yaml", '"Bundles"', rev,
          {"name": "Community Center bundles", "group": "Community Center", "order": 10, "sections": bundles(text)})

    art, rev_a = load(src, "Artifacts")
    minerals, rev_m = load(src, "Minerals")
    museum_sections = [{"id": "artifacts", "name": "Artifacts",
                        "items": items_from_tables(dict(sections(art, 2))["Artifacts"])}]
    for heading in ("Foraged Minerals", "Gems", "Geode Minerals"):
        museum_sections.append({"id": slug(heading), "name": heading,
                                "items": items_from_tables(dict(sections(minerals, 2))[heading])})
    write(out / "museum.yaml", f'"Artifacts" (rev {rev_a}) and "Minerals"', rev_m,
          {"name": "Museum", "group": "Collections", "order": 20, "sections": museum_sections})

    fish_text, rev = load(src, "Fish")
    fish_notes = {"Where": "location", "Season": "season", "Time": "time", "Weather": "weather"}
    fish_sections = []
    for heading, body in sections(fish_text, 3):
        if heading in ("Fishing Pole Fish", "Night Market Fish", "Legendary Fish", "Legendary Fish II", "Crab Pot Fish"):
            fish_sections.append({"id": slug(heading), "name": heading, "items": items_from_tables(body, fish_notes)})
    write(out / "fish.yaml", '"Fish"', rev, {"name": "Fish", "group": "Collections", "order": 30, "sections": fish_sections})

    text, rev = load(src, "Cooking")
    write(out / "cooking.yaml", '"Cooking"', rev, {"name": "Cooking recipes", "group": "Collections", "order": 40,
                                                   "sections": [{"id": "recipes", "name": "Recipes", "items": cooking(text)}]})

    text, rev = load(src, "Crafting")
    skip = {"Achievements", "Crafted goods outside the farm", "References", "History"}
    crafting_sections = [{"id": slug(h), "name": h, "items": items_from_tables(b, {"Recipe from": "recipe source"})}
                         for h, b in sections(text, 2) if h not in skip]
    write(out / "crafting.yaml", '"Crafting"', rev, {"name": "Crafting recipes", "group": "Collections", "order": 50,
                                                     "sections": [s for s in crafting_sections if s["items"]]})


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--link":
        relink(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 3:
        main(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
