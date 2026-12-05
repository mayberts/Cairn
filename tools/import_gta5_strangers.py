"""Build the GTA V Strangers and Freaks checklist for Michael and Trevor from the GTA Wiki.

Usage:
    curl -s 'https://gta.fandom.com/api.php?action=parse&page=Strangers_and_Freaks&prop=wikitext|revid&format=json' \\
        > /tmp/gta5-strangers.json
    uv run python tools/import_gta5_strangers.py /tmp/gta5-strangers.json packs

Writes packs/gta5/story/checklists/strangers-and-freaks.yaml: Michael's 12 and Trevor's 29
missions (including the five rampages and the four bail bonds), with what to do, when each
unlocks and where it starts. Franklin's are on the 100% completion checklist. The wiki colours
each mission cell by protagonist; that colour decides the section. Ticked by hand. GTA Wiki
text is licensed CC BY-SA (https://www.fandom.com/licensing); see docs/research/gta5-sources.md.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

WIKI = "https://gta.fandom.com/wiki/"
PAGE = "Strangers_and_Freaks"
COLOURS = {"#6db7d1": "michael", "#fea252": "trevor", "#abebaa": "franklin"}
EXPECTED = {"michael": 12, "trevor": 29}
# The three final missions name the endings; an unlock that names them says only that.
ENDINGS = ("Something Sensible", "The Time's Come", "The Third Way")


def clean(text: str) -> str:
    """Wiki markup to plain text: links to their label, no files, spans, refs or templates."""
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text)
    text = re.sub(r"\{\{Small\|([^{}]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:file|image):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", ", ", text)
    text = re.sub(r"</?(?:span|center)[^>]*>", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = text.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", text).strip(" ,")


def split_cell(raw: str) -> tuple[str, str]:
    """'attrs|content' -> (attrs, content): the first '|' outside links and templates."""
    depth = 0
    for i, ch in enumerate(raw):
        if raw.startswith(("[[", "{{"), i):
            depth += 1
        elif raw.startswith(("]]", "}}"), i):
            depth -= 1
        elif ch == "|" and depth == 0:
            return raw[:i], raw[i + 1:]
    return "", raw


def table(body: str) -> list[dict[str, tuple[str, str]]]:
    """The section's table as rows of {header: (attrs, content)}, with rowspans filled in."""
    lines = body[body.index("{|"):body.index("\n|}")].split("\n")
    headers = [clean(split_cell(line[1:])[1]) for line in lines if line.startswith("!")]
    rows, spans = [], {}  # spans: column -> [rows left, cell]
    for chunk in "\n".join(lines).split("\n|-")[1:]:
        cells = [split_cell(line[1:]) for line in chunk.split("\n") if line.startswith("|") and not line.startswith("|-")]
        row, it = {}, iter(cells)
        for col in headers:
            if spans.get(col, [0])[0] > 0:
                spans[col][0] -= 1
                row[col] = spans[col][1]
                continue
            cell = next(it, None)
            if cell is None:
                break
            row[col] = cell
            span = re.search(r'rowspan="(\d+)"', cell[0])
            if span and int(span.group(1)) > 1:
                spans[col] = [int(span.group(1)) - 1, cell]
        if row:
            rows.append(row)
    return rows


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def missions(wikitext: str) -> dict[str, list[dict]]:
    """{"michael": [...], "trevor": [...]} in page order."""
    wikitext = wikitext[:wikitext.index("==Cut Missions==")]
    parts = re.split(r"^==([^=].*?)==\s*$", wikitext, flags=re.M)
    out: dict[str, list[dict]] = {"michael": [], "trevor": [], "franklin": []}
    for character, body in zip(parts[1::2], parts[2::2]):
        if "{|" not in body:
            continue
        for row in table(body):
            if character == "Maude Eccles":  # one row per bail bond target, all Trevor's
                target, where = clean(row["Target"][1]), clean(row["Location"][1])
                out["trevor"].append({"id": slug(f"bail-bond-{target}"), "name": f"Bail bond: {target}",
                                      "notes": f"For Maude Eccles. Unlocked: {clean(row['Unlocked'][1])}. Location: {where}.",
                                      "links": [WIKI + "Bail_Bond"]})
                continue
            key = "Rampage" if character == "Rampages" else "Missions"
            attrs, content = row[key]
            colour = re.search(r"background: (#[0-9a-f]{6})", attrs)
            link = re.search(r"\[\[([^|\]]+)", content)
            if not colour or colour.group(1) not in COLOURS or not link:
                raise SystemExit(f"{character}: can't read mission cell {content!r}")
            who, title = COLOURS[colour.group(1)], clean(content)
            name = f"Rampage: {title}" if character == "Rampages" else f"{character}: {title}"
            notes = [clean(row["Description"][1]) + "." if "Description" in row else ""]
            unlocked = clean(row["Unlocked"][1])
            if any(e in unlocked for e in ENDINGS):
                unlocked = "After the last story mission, in some endings"
            notes.append(f"Unlocked: {unlocked}.")
            where = clean(row["Locations"][1]) if row.get("Locations") else ""
            if where and where.rstrip(".") != "Determinant":
                notes.append(f"Location: {where.rstrip('.')}.")
            out[who].append({"id": slug(name), "name": name, "notes": " ".join(n for n in notes if n).replace("..", "."),
                             "links": [WIKI + link.group(1).split("#")[0].strip().replace(" ", "_")]})
    for who, n in EXPECTED.items():
        if len(out[who]) != n:
            raise SystemExit(f"{who}: found {len(out[who])} missions, expected {n}")
    return out


def main(src: Path, packs: Path) -> None:
    page = json.loads(src.read_text())["parse"]
    found = missions(page["wikitext"]["*"])
    body = {"name": "Strangers and Freaks", "group": "Side missions", "order": 30, "sections": [
        {"id": "michael", "name": "Michael", "items": found["michael"]},
        {"id": "trevor", "name": "Trevor", "items": found["trevor"]},
    ]}
    header = (
        "# Generated by tools/import_gta5_strangers.py from the GTA Wiki page\n"
        f'# "Strangers and Freaks" (revision {page["revid"]}), CC BY-SA:\n'
        f"# {WIKI}{PAGE}\n"
        "# This file is adapted from that page and shared under the same licence (CC BY-SA).\n"
        "# Franklin's Strangers and Freaks are on the 100% completion checklist.\n"
        "# Re-running the importer overwrites this file.\n"
    )
    path = packs / "gta5" / "story" / "checklists" / "strangers-and-freaks.yaml"
    path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=120))
    print(f"wrote {path}: {len(found['michael'])} Michael, {len(found['trevor'])} Trevor")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
