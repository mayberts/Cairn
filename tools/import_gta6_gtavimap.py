"""Build Grand Theft Auto VI's collectible checklists from GTAVIMap's data.

Usage:
    mkdir -p /tmp/gta6 && cd /tmp/gta6 && B=https://jeanropke.github.io/GTAVIMap
    curl -s "$B/locales/en.json" -o en.json && curl -s "$B/data/gtavi/regions.json" -o regions.json
    for f in cocaine-flamingos doubloons luxury-watches collectible-cards style-magazines magazine-collections \\
        scanning-collections book-swaps 1010-murals catalog-locations stunt-jumps base-jumps aerial-stunts; do
        curl -s "$B/data/gtavi/native-$f.json" -o "native-$f.json"; done
    cd - && uv run python tools/import_gta6_gtavimap.py /tmp/gta6 packs

GTAVIMap (https://jeanropke.github.io/GTAVIMap/) says: "You may reuse the data collected by
GTAVIMap, subject to the rights of the game's owners." Only its data is used: none of its source
code, map tiles or screenshots. Its data was recovered from the game's files, so it notes that some
places are estimated or depend on progress. See docs/research/gta6-sources.md.

Writes packs/gta6/story/checklists/*.yaml, and for each checklist a markers/<category>.yaml of map
pins that are its entries (the checklist owns the category; a pin's id is its entry's id). Entry ids
are GTAVIMap's own keys (lower case, hyphens). Entries the data doesn't name are numbered and given
the nearest named area.

The map is the GTA Wiki's GTA VI overview image, from gtadb.org's map tiles (CC BY 4.0), loaded at
runtime (packs/gta6/game.yaml). Its wiki interactive map puts in-game position (x, y) at 2x + 24576,
2y + 20480 (origin bottom-left, 45056 high), and the 2560-pixel overview image is 13.6 of those units
to a pixel. That fits the 461 points both maps share (stunts and WAiNK scans) to a median of 20 m.
See docs/research/gta6-sources.md.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import yaml

SITE = "https://jeanropke.github.io/GTAVIMap/"


class Data:
    def __init__(self, src: Path):
        self.src = src
        self.en = json.loads((src / "en.json").read_text())
        districts = next(g for g in json.loads((src / "regions.json").read_text()) if g["key"] == "districts")
        # The most local names win: counties and the state are only used far from any town.
        self.areas = [(m["x"], m["y"], m["title"]) for m in districts["markers"] if not m.get("importance")]

    def group(self, file: str, key: str) -> dict:
        for g in json.loads((self.src / f"native-{file}.json").read_text()):
            if isinstance(g, dict) and g.get("key") == key:
                return g
        raise SystemExit(f"native-{file}.json: no group {key!r}")

    def name(self, key: str) -> str:
        return self.en.get(f"base.{key}.name", "").strip()

    def hint(self, key: str) -> str:
        """Where exactly to look ("Check the end of the west bench at Courthouse station."),
        when the data has it. Wiki-style [[links]] become plain text, and a "see this [[link]]"
        sentence goes, since the page it points at isn't here."""
        text = self.en.get(f"base.{key}.hint", "")
        text = re.sub(r"[^.]*\bsee this \[\[[^]]*\]\][^.]*\.?", "", text)  # points at a page we don't have
        text = re.sub(r"\[\[(?:[^]|]*\|)?([^]]*)\]\]", r"\1", text)
        return " ".join(text.split())

    def area(self, m: dict) -> str:
        return min(self.areas, key=lambda a: math.hypot(a[0] - m["x"], a[1] - m["y"]))[2]


# The overview image: 2560 x 3313 pixels for the wiki map's 34816 x 45056 units.
IMAGE_SCALE = 13.6


def pin(m: dict) -> list[float]:
    """In-game metres to the overview image's [-y, x] pixels."""
    return [round(-(24576 - 2 * m["y"]) / IMAGE_SCALE, 2), round((2 * m["x"] + 24576) / IMAGE_SCALE, 2)]


def item_id(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def entries(d: Data, file: str, key: str, label: str | None = None, expected: int | None = None,
            notes: str | None = None) -> list[dict]:
    """One entry per marker: its own name, or `label N, near <area>` when the data has none."""
    markers = d.group(file, key)["markers"]
    if expected is not None and len(markers) != expected:
        raise SystemExit(f"{key}: expected {expected} markers, got {len(markers)}")
    out, seen = [], set()
    for n, m in enumerate(markers, 1):
        i = item_id(m["key"])
        if i in seen:
            raise SystemExit(f"{key}: duplicate id {i}")
        seen.add(i)
        name = d.name(m["key"]) if label is None else ""
        if not name:
            if label is None:
                raise SystemExit(f"{key}: {m['key']} has no name")
            name = f"{label} {n}"
        desc = d.en.get(f"base.{m['key']}.desc", "").strip()
        if "native content data" in desc:  # the site's own caveat, not a description of the place
            desc = ""
        text = " ".join(t for t in (desc, f"Near {d.area(m)}.", d.hint(m["key"]), notes) if t)
        out.append({"id": i, "name": name, "notes": text, "_area": d.area(m), "_pos": pin(m)})
    names = [e["name"] for e in out]
    for e in out:  # two entries with one name (the data has a few): tell them apart by area
        if names.count(e["name"]) > 1:
            e["name"] = f"{e['name']} ({e['_area']})"
        del e["_area"]
    return out


def trash_art(d: Data) -> list[dict]:
    """Geographies of Trash: every piece shares its kind's name, so number them within each kind."""
    out, counts = [], {}
    for m in d.group("scanning-collections", "native_ahol_street_art")["markers"]:
        kind = re.fullmatch(r"trash_([a-z_]+?)_(\d+)", m["key"])
        if not kind:
            raise SystemExit(f"Geographies of Trash: unexpected key {m['key']!r}")
        k = kind.group(1).replace("_", " ")
        counts[k] = counts.get(k, 0) + 1
        out.append({"id": item_id(m["key"]), "name": f"{k.capitalize()} {int(kind.group(2))}",
                    "notes": " ".join(t for t in (f"Near {d.area(m)}.", d.hint(m["key"])) if t), "_pos": pin(m)})
    if len(out) != 112:
        raise SystemExit(f"Geographies of Trash: expected 112, got {len(out)}")
    return out


HEADER = ("# Generated by tools/import_gta6_gtavimap.py from GTAVIMap's data:\n"
          f"# {SITE} (\"You may reuse the data collected by GTAVIMap, subject to the rights of the\n"
          "# game's owners.\") Re-running the importer overwrites this file.\n")


def category_id(stem: str) -> str:
    """The pin category a checklist owns (mode.yaml lists them)."""
    return stem.replace("-", "_")


def write(packs: Path, stem: str, name: str, group: str, order: int, sections: list[dict]) -> None:
    mode = packs / "gta6" / "story"
    (mode / "checklists").mkdir(parents=True, exist_ok=True)
    (mode / "markers").mkdir(parents=True, exist_ok=True)
    pins = [{"id": it["id"], "name": it["name"], "pos": it.pop("_pos"), "notes": it["notes"]}
            for sec in sections for it in sec["items"]]
    body = {"name": name, "group": group, "order": order, "markers": category_id(stem), "sections": sections}
    path = mode / "checklists" / f"{stem}.yaml"
    path.write_text(HEADER + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=120))
    (mode / "markers" / f"{category_id(stem)}.yaml").write_text(
        HEADER + "# Positions: in-game metres onto the GTA Wiki's overview image (see the importer).\n" +
        "".join(f"- id: {p['id']}\n  name: {json.dumps(p['name'], ensure_ascii=False)}\n  pos: {p['pos']}\n"
                f"  notes: {json.dumps(p['notes'], ensure_ascii=False)}\n" for p in pins))
    print(f"wrote {path}: {sum(len(s['items']) for s in sections)} entries and pins")


def section(sid: str, name: str, items: list[dict]) -> dict:
    return {"id": sid, "name": name, "items": items}


def main(src: Path, packs: Path) -> None:
    d = Data(src)
    one = lambda stem, name, group, order, items: write(packs, stem, name, group, order,  # noqa: E731
                                                        [section("all", name, items)])

    one("cocaine-flamingos", "Cocaine flamingos", "Collectibles", 20,
        entries(d, "cocaine-flamingos", "native_cocaine_flamingos", "Cocaine flamingo", 125))
    one("doubloons", "Doubloons", "Collectibles", 21, entries(d, "doubloons", "native_doubloons", "Doubloon", 99))
    one("luxury-watches", "Luxury watches", "Collectibles", 22,
        entries(d, "luxury-watches", "native_luxury_watches", expected=39))

    cards = [g for g in json.loads((src / "native-collectible-cards.json").read_text()) if isinstance(g, dict)]
    write(packs, "collectible-cards", "Collectible cards", "Collectibles", 23,
          [section(item_id(g["key"].removeprefix("native_cards_")), d.name(g["key"]) or g["key"],
                   entries(d, "collectible-cards", g["key"]))
           for g in cards])

    write(packs, "magazines", "Magazines", "Collectibles", 24, [
        section("style", "Style magazines (scan with WAiNK for new styles)",
                entries(d, "style-magazines", "native_style_magazines", expected=28)),
        section("tattoo", "Tattoo magazines (scan with WAiNK for tattoos)",
                entries(d, "magazine-collections", "native_tattoo_magazines", expected=17)),
    ])
    write(packs, "waink-scans", "WAiNK scans", "Collectibles", 25, [
        section("landmarks", "Landmarks", entries(d, "scanning-collections", "native_waink_landmarks", expected=31)),
        section("curiosities", "Curiosities",
                entries(d, "scanning-collections", "native_waink_curiosities", expected=35)),
        section("sculptures", "Sculptures", entries(d, "scanning-collections", "native_waink_sculptures", expected=23)),
        section("no-flusher", "No Flusher tags (Vice Beach)",
                entries(d, "scanning-collections", "native_waink_no_flusher_tags", expected=15)),
        section("peewees", "Peewees billboards",
                entries(d, "scanning-collections", "native_waink_peewees_billboards", expected=4)),
    ])
    one("geographies-of-trash", "Geographies of Trash", "Collectibles", 26,
        trash_art(d))
    write(packs, "diving", "Diving", "Collectibles", 27, [
        section("discoveries", "Underwater discoveries (swim close to register)",
                entries(d, "scanning-collections", "native_underwater_discoveries", expected=33)),
        section("kenton", "Kenton's treasures", entries(d, "catalog-locations", "native_kentons_treasures", expected=7)),
    ])
    write(packs, "odds-and-ends", "Odds and ends", "Collectibles", 28, [
        section("book-swaps", "Book swaps", entries(d, "book-swaps", "native_book_swaps", "Book swap", 7)),
        section("murals", "1010 murals (photograph them)", entries(d, "1010-murals", "native_1010_murals", "1010 mural", 5)),
        section("playlists", "Unique playlists (flyers and posters)",
                entries(d, "scanning-collections", "native_unique_playlists", "Playlist flyer", 7)),
        section("meditations", "Meditations", entries(d, "catalog-locations", "native_meditations", expected=11)),
    ])

    one("stunt-jumps", "Stunt jumps", "Stunts", 30, entries(d, "stunt-jumps", "native_stunt_jumps", expected=130))
    one("base-jumps", "Base jumps", "Stunts", 31, entries(d, "base-jumps", "native_base_jumps", expected=25))
    one("knife-flights", "Knife Flights", "Stunts", 32, entries(d, "aerial-stunts", "native_knife_flights", expected=40))
    one("under-the-bridges", "Under the Bridges", "Stunts", 33,
        entries(d, "aerial-stunts", "native_under_bridges", expected=202))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
