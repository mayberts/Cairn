"""Add descriptions to the RDR2 story markers made by import_rdr2_story_collectibles.py.

Usage (after import_rdr2_story_collectibles.py, which overwrites the marker files):
    uv run python tools/import_rdr2_story_notes.py /tmp/rdomap packs [--cache DIR]

Adds `notes` (and a wiki link) to:
    orchids            species description, from jeanropke/RDOMap langs/en.json (Unlicense)
    legendary_animals  the animal's name and area, from the Red Dead Wiki "Legendary Animals" page
    legendary_fish     where it lives and its bait, from the wiki's legendary fish pages
    rock_carvings      where to find it, from the wiki "Rock Carvings" page
    dinosaur_bones     where to find it, from the wiki "Dinosaur Bones" page
    dreamcatchers      where to find it, from the wiki "Dreamcatchers" page
    cigarette_cards    the card and where it is, from the wiki's 12 "... Card Set" pages
    graves             where it is, from the wiki "Paying Respects" page, with no names
    settlements        town type, region and state, from each town's wiki page
  and to Red Dead Online markers (written by import_jeanropke.py, so run this after it too):
    fast_travel        the town, and whether Story mode has a stagecoach stop there
    flower             the species description, from the wiki "American Wild Flowers" page

Wiki text is CC BY-SA (https://www.fandom.com/licensing). Files that get wiki
notes say so in their header and are shared under the same licence; their
positions stay Unlicense. Rock carvings are matched by number: the wiki's
order matches RDOMap's at every carving whose clue names a specific place.
Dinosaur bones and dreamcatchers are numbered differently in the two sources,
so BONES and DREAMCATCHERS below map each wiki row to its marker. Each pair was
checked by drawing the markers on Rockstar's map tiles and reading the clue
against the map lettering it refers to (docs/research/rdr2-story-collectibles.md).

Cigarette cards: each set page lists its 12 cards in card-number order with the
place each is found. A card gets the wiki row's text only when both agree: row
k is card #k, and card #k lies near the place that row names (positions from
RDOMap and the settlements layer). Cards whose row names no place we can
position, or whose position does not fit, get no note.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

API = "https://reddead.fandom.com/api.php"
WIKI = "https://reddead.fandom.com/wiki/"
MARKERS = Path("rdr2") / "story" / "markers"

# Our legendary-animal ids -> the animal column on the wiki's RDR2 table.
ANIMALS = {
    "bear": "Grizzly Bear", "beaver": "Beaver", "big-horn": "Bighorn Ram", "boar": "Boar", "buck": "Buck",
    "buffalo": "Bison", "bullgator": "Bullgator", "cougar": "Cougar", "coyote": "Coyote", "elk": "Elk",
    "fox": "Fox", "moose": "Moose", "panther": "Panther", "pronghorn": "Pronghorn",
    "white-buffalo": "White Bison", "wolf": "Wolf",
}
# Our legendary-fish ids -> wiki page names.
FISH = {
    "bass-large-mouth": "Legendary Largemouth Bass", "bass-rock": "Legendary Rock Bass",
    "bass-small-mouth": "Legendary Smallmouth Bass", "bluegill": "Legendary Bluegill",
    "catfish-bullhead": "Legendary Bullhead Catfish", "catfish-channel": "Legendary Channel Catfish",
    "gar-long-nose": "Legendary Longnose Gar", "muskie": "Legendary Muskie", "perch": "Legendary Perch",
    "pickeral-chain": "Legendary Chain Pickerel", "pickeral-redfin": "Legendary Redfin Pickerel",
    "pike-northern": "Legendary Northern Pike", "salmon-sockeye": "Legendary Sockeye Salmon",
    "sturgeon-lake": "Legendary Lake Sturgeon", "trout-steelhead": "Legendary Steelhead Trout",
}

# Wiki "Dinosaur Bones": (state section, row number) -> marker id.
BONES = {
    ("Ambarino", 1): "bone-06", ("Ambarino", 2): "bone-14", ("Ambarino", 3): "bone-15",
    ("Ambarino", 4): "bone-16", ("Ambarino", 5): "bone-17",
    ("Lemoyne", 1): "bone-02", ("Lemoyne", 2): "bone-03",
    ("New Hanover", 1): "bone-23", ("New Hanover", 2): "bone-07", ("New Hanover", 3): "bone-08",
    ("New Hanover", 4): "bone-13", ("New Hanover", 5): "bone-19", ("New Hanover", 6): "bone-18",
    ("New Hanover", 7): "bone-20", ("New Hanover", 8): "bone-21", ("New Hanover", 9): "bone-22",
    ("New Hanover", 10): "bone-01", ("New Hanover", 11): "bone-25", ("New Hanover", 12): "bone-04",
    ("West Elizabeth", 1): "bone-26", ("West Elizabeth", 2): "bone-05", ("West Elizabeth", 3): "bone-24",
    ("New Austin", 1): "bone-11", ("New Austin", 2): "bone-12", ("New Austin", 3): "bone-09",
    ("New Austin", 4): "bone-10", ("New Austin", 5): "bone-28", ("New Austin", 6): "bone-27",
    ("New Austin", 7): "bone-29", ("New Austin", 8): "bone-30",
}
# Wiki "Dreamcatchers": row number -> marker number.
DREAMCATCHERS = {1: 3, 2: 4, 3: 1, 4: 2, 5: 10, 6: 9, 7: 12, 8: 5, 9: 8, 10: 7,
                 11: 19, 12: 17, 13: 18, 14: 16, 15: 15, 16: 13, 17: 11, 18: 6, 19: 20, 20: 14}

# RDOMap grave keys end in the buried character's initials; the wiki lists graves by
# name. Names are story spoilers, so they are used here only to match, never written.
GRAVES = {"am": "Arthur Morgan", "dc": "Davey Callander", "ef": "Eagle Flies", "hm": "Hosea Matthews",
          "jc": "Jenny Kirk", "kd": "Kieran Duffy", "ls": "Lenny Summers", "sg": "Susan Grimshaw",
          "sm": "Sean MacGuire"}
# Wiki card set pages -> our set names (Z-eus/RDR2-Cigarette-Card-Location's).
CARD_SETS = {
    "Amazing Inventions Card Set": "Amazing Inventions",
    "Artists, Writers, & Poets Card Set": "Artists, Writers & Poets",
    "Famous Gunslingers Card Set": "Famous Gunslingers & Outlaws",
    "Fauna of America Card Set": "Fauna of North America",
    "Flora of America Card Set": "Flora of North America",
    "Gems of Beauty Card Set": "Fairest Flowers & Gems of Beauty",
    "Horses Card Set": "Breeds of Horses",
    "Marvels of Travel Card Set": "Marvels of Travel & Locomotion",
    "Prominent Americans Card Set": "Prominent Americans",
    "Stars of the Stage Card Set": "Stars of the Stage",
    "Vistas of America Card Set": "Vistas, Scenery & Cities of America",
    "World Champions Card Set": "The World's Champions",
}
# Places whose first RDOMap match is a stray Online point: use these keys instead.
PLACE_KEYS = {"emerald_ranch": "gfh_emerald_ranch_train_station", "fort_wallace": "mpgc_travel_visit_fort_wallace",
              "wallace_station": "gfh_wallace_train_station"}
TOWNS = {"saint_denis", "blackwater", "armadillo", "valentine", "rhodes", "annesburg", "strawberry",
         "tumbleweed", "van_horn_trading_post"}
NEAR, NEAR_TOWN = 6.5, 9.0  # map units (about 1.5 and 2 km)
# Cards whose named place has no open position, checked by hand instead: each card was
# drawn on Rockstar's map tiles and found where that place's own wiki page puts it
# (docs/research/rdr2-story-collectibles.md, "The last 13 cigarette cards").
CHECKED_CARDS = {
    ("Artists, Writers & Poets", 1),          # Braithwaite Manor: in the middle of the manor grounds
    ("Marvels of Travel & Locomotion", 7),    # Braithwaite Manor boathouse: on the lakeshore by the manor
    ("Prominent Americans", 1),               # Southfield Flats: south-west of the larger pond
    ("Stars of the Stage", 1),                # Robard Farm: "within the Southfield Flats, north of the larger lake"
    ("Famous Gunslingers & Outlaws", 6),      # Fairvale Shanty: "far to the north of O'Creagh's Run"
    ("Famous Gunslingers & Outlaws", 10),     # row names Fort Wallace & Bluewater Marsh; the card is in Bluewater Marsh
    ("Fauna of North America", 1),            # Vetter's Echo: south-west of Hanging Dog Ranch
    ("Flora of North America", 11),           # Vetter's Echo (same cabin)
    ("The World's Champions", 1),             # Huron Glen: "roughly due west of the Van Horn Trading Post"
    ("The World's Champions", 2),             # Clawson's Rest: "northeast of Cattail Pond and west of the Dakota River"
    ("The World's Champions", 11),            # Clawson's Rest (same shack)
    ("The World's Champions", 6),             # Old Trail Rise (north of the Scarlett Meadows horse shop)
}
# Cards whose position disagrees with the wiki and could not be explained: the text is
# kept, with a warning.
DOUBTFUL_CARDS = {("Breeds of Horses", 8)}  # wiki: Fort Wallace; the card is in Grizzlies East


def page_link(title: str) -> str:
    return WIKI + urllib.parse.quote(title.replace(" ", "_"), safe="_(),'!.\"")


def plain(text: str) -> str:
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>|<[^>]+>|'''|''", "", text, flags=re.S)
    return re.sub(r"\s+", " ", text).strip()


def wiki(page: str, cache: Path | None) -> tuple[str, int]:
    local = cache / (re.sub(r"[^A-Za-z0-9]+", "_", page) + ".json") if cache else None
    if local and local.is_file():
        data = json.loads(local.read_text(encoding="utf-8"))
    else:
        q = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "wikitext|revid",
                                    "redirects": 1, "format": "json"})
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "Cairn pack importer"})
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
            data = json.loads(r.read())
        if local:
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text(json.dumps(data), encoding="utf-8")
    return data["parse"]["wikitext"]["*"], data["parse"]["revid"]


def table_rows(text: str) -> list[list[str]]:
    rows = []
    for chunk in re.split(r"\n\|-[^\n]*", text)[1:]:
        cells = []
        for line in chunk.splitlines():
            if line.startswith("|") and not line.startswith("|}"):
                cells += [c.strip() for c in line[1:].split("||")]
        if cells:
            rows.append(cells)
    return rows


def load(packs: Path, category: str, where: Path = MARKERS) -> tuple[str, list[dict]]:
    path = packs / where / f"{category}.yaml"
    text = path.read_text(encoding="utf-8")
    head = "".join(line + "\n" for line in text.splitlines() if line.startswith("#"))
    head = re.sub(r"# Notes adapted from the Red Dead Wiki.*", "", head, flags=re.S)  # re-runs replace it
    return head, yaml.safe_load(text) or []


def save(packs: Path, category: str, head: str, markers: list[dict], credit: str | None,
         where: Path = MARKERS) -> None:
    if credit:
        head += (f"# Notes adapted from the Red Dead Wiki ({credit}), CC BY-SA; this file is shared under\n"
                 "# the same licence (positions: as above). Added by tools/import_rdr2_story_notes.py.\n")
    path = packs / where / f"{category}.yaml"
    path.write_text(head + yaml.safe_dump(markers, sort_keys=False, allow_unicode=True, width=100,
                                          default_flow_style=None), encoding="utf-8")
    print(f"  {path}: notes on {sum(1 for m in markers if m.get('notes'))} of {len(markers)}")


def with_note(marker: dict, notes: str, link: str | None) -> dict:
    out = {k: v for k, v in marker.items() if k not in ("notes", "links")}
    out["notes"] = notes
    if link:
        out["links"] = [link]
    return out


def orchids(rdomap: Path, packs: Path) -> None:
    en = json.loads((rdomap / "langs" / "en.json").read_text(encoding="utf-8"))
    head, markers = load(packs, "orchids")
    out = []
    for m in markers:
        slug = re.sub(r"-\d+$", "", m["id"]).replace("-", "_")
        desc = en.get(f"map.singleplayer.sp_orchid_{slug}.desc", "")
        out.append(with_note(m, desc, None) if desc else m)
    save(packs, "orchids", head, out, None)


def legendary_animals(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Legendary Animals", cache)
    section = text[text.index("==''Red Dead Redemption 2''=="):text.index("==''Red Dead Online''==")]
    table = section[section.index("{|"):section.index("|}") + 2]
    by_animal = {}
    for cells in table_rows(table):
        target = re.match(r"\[\[([^\]|]+)", cells[0])
        animal, name, where = plain(cells[0]), plain(cells[1]), plain(cells[2])
        # Unlock missions are story spoilers; a challenge is not.
        unlock = plain(cells[3]) if len(cells) > 3 and "Challenge" in cells[3] else ""
        by_animal[animal] = (target.group(1) if target else animal, name, where, unlock)
    head, markers = load(packs, "legendary_animals")
    out = []
    for m in markers:
        page, name, where, unlock = by_animal[ANIMALS[m["id"]]]
        called = f"Known as {name}. " if name else ""
        area = where[0].lower() + where[1:] if where.split(" ")[0] in ("North", "South", "East", "West") else f"around {where}"
        after = f" Appears after {unlock}." if unlock else ""
        out.append(with_note(m, f"{called}Roams {area}.{after} Use Eagle Eye to follow its three clues.",
                             page_link(page)))
    save(packs, "legendary_animals", head, out, f'"Legendary Animals", revision {rev}')


def legendary_fish(packs: Path, cache: Path | None) -> None:
    fishing, frev = wiki("Fishing", cache)
    species = fishing[fishing.index("==Species=="):fishing.index("==Locations==")]
    bait = {}
    for cells in table_rows(species):
        if len(cells) >= 6:
            bait[plain(cells[4])] = plain(cells[5])
    head, markers = load(packs, "legendary_fish")
    out, revs = [], [f'"Fishing" ({frev})']
    for m in markers:
        page = FISH[m["id"]]
        text, rev = wiki(page, cache)
        revs.append(f"{page.removeprefix('Legendary ')} ({rev})")
        loc = re.search(r"\|\s*loc\s*=\s*(.+)", text)
        where = plain(loc.group(1)) if loc else ""
        parts = [f"Lives in: {where}." if where else "", f"Bait: {bait[page]}." if page in bait else "",
                 "Needs the legendary fishing map and special lures from the stranger mission A Fisher of Fish."]
        out.append(with_note(m, " ".join(p for p in parts if p), page_link(page)))
    save(packs, "legendary_fish", head, out, "pages " + ", ".join(revs))


def rock_carvings(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Rock Carvings", cache)
    rows = [c for c in table_rows(text[text.index("Locations"):]) if c and c[0].isdigit()]
    head, markers = load(packs, "rock_carvings")
    if len(rows) != len(markers):
        raise SystemExit(f"wiki lists {len(rows)} rock carvings, the pack has {len(markers)}")
    out = [with_note(m, plain(row[-1]), page_link("Rock Carvings")) for m, row in zip(markers, rows)]
    save(packs, "rock_carvings", head, out, f'"Rock Carvings", revision {rev}')


def matched(packs: Path, category: str, page: str, rev: int, clues: dict[str, str]) -> None:
    head, markers = load(packs, category)
    if set(clues) != {m["id"] for m in markers}:
        raise SystemExit(f"{category}: the wiki rows no longer cover the markers one to one")
    out = [with_note(m, clues[m["id"]], page_link(page)) for m in markers]
    save(packs, category, head, out, f'"{page}", revision {rev}')


def dinosaur_bones(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Dinosaur Bones", cache)
    clues = {}
    for state, body in re.findall(r"^===\s*([^=]+?)\s*===\s*$(.*?)(?=^==|\Z)", text, flags=re.M | re.S):
        for cells in table_rows(body):
            if cells[0].isdigit():
                clues[BONES[(state, int(cells[0]))]] = f"{plain(cells[1])}: {plain(cells[-1])}"
    matched(packs, "dinosaur_bones", "Dinosaur Bones", rev, clues)


def dreamcatchers(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Dreamcatchers", cache)
    rows = [c for c in table_rows(text[text.index("==Locations=="):]) if c and c[0].isdigit()]
    clues = {f"dreamcatcher-{DREAMCATCHERS[int(c[0])]:02d}": f"{plain(c[1])}: {plain(c[-1])}" for c in rows}
    matched(packs, "dreamcatchers", "Dreamcatchers", rev, clues)


def place_index(rdomap: Path, packs: Path) -> dict[str, tuple[float, float]]:
    """Lower-case key -> [lat, lng], from every RDOMap object with a position, plus settlements."""
    index: dict[str, tuple[float, float]] = {}

    def walk(x):
        if isinstance(x, dict):
            lat, lng = x.get("lat", x.get("x")), x.get("lng", x.get("y"))
            if isinstance(lat, (int, float)) and isinstance(lng, (int, float)):
                for v in x.values():
                    if isinstance(v, str):
                        index.setdefault(v.lower(), (float(lat), float(lng)))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    for f in sorted((rdomap / "data").glob("*.json")):
        walk(json.loads(f.read_text(encoding="utf-8")))
    for m in yaml.safe_load((packs / MARKERS / "settlements.yaml").read_text(encoding="utf-8")):
        index[f"town:{slug(m['name'])}"] = tuple(m["pos"])
    return index


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower().replace("'", "").replace("é", "e")).strip("_")


def place(index: dict, name: str) -> tuple[float, float] | None:
    s = slug(name)
    if s in PLACE_KEYS:
        return index.get(PLACE_KEYS[s])
    for key in (f"town:{s}", f"fasttravel.{s}", f"landmark_{s}", f"settlement_{s}", f"homestead_{s}",
                f"hideout_{s}", f"shack_{s}", f"discoverable_{s}", s, f"gfh_{s}", f"{s}_1"):
        if key in index:
            return index[key]
    return None


def cigarette_cards(rdomap: Path, packs: Path, cache: Path | None) -> None:
    index = place_index(rdomap, packs)
    head, markers = load(packs, "cigarette_cards")
    by_name = {m["name"]: m for m in markers}
    notes, revs, skipped = {}, [], []
    for page, set_name in CARD_SETS.items():
        text, rev = wiki(page, cache)
        revs.append(f"{page.removesuffix(' Card Set')} ({rev})")
        rows = [c for c in table_rows(text[text.index("{|"):]) if len(c) >= 4]
        for number, (card, where, state, note) in enumerate((r[:4] for r in rows), 1):
            m = by_name.get(f"{set_name} #{number}")
            target = re.match(r"\s*\[\[([^\]|]+)", where)
            spot = place(index, target.group(1) if target else plain(where))
            limit = NEAR_TOWN if spot and slug(target.group(1) if target else plain(where)) in TOWNS else NEAR
            text_note = f"{plain(card)}. {plain(where)}, {plain(state)}: {plain(note)}"
            if m and (set_name, number) in DOUBTFUL_CARDS:
                text_note += (" Note: the wiki puts this card here, but this pin is somewhere else and the"
                              " two sources disagree; check in-game.")
            elif not m or ((set_name, number) not in CHECKED_CARDS and (
                    not spot or ((m["pos"][0] - spot[0]) ** 2 + (m["pos"][1] - spot[1]) ** 2) ** 0.5 > limit)):
                skipped.append(f"{set_name} #{number}")
                continue
            notes[m["id"]] = (text_note, page_link(page))
    out = [with_note(m, *notes[m["id"]]) if m["id"] in notes else m for m in markers]
    save(packs, "cigarette_cards", head, out, "card set pages " + ", ".join(revs))
    print(f"    no note (place unknown or does not fit): {', '.join(skipped)}")


def graves(rdomap: Path, packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Paying Respects", cache)
    section = text[text.index("== Locations =="):text.index("== Trivia ==")]
    where = {plain(m.group(1)): plain(m.group(2))
             for m in re.finditer(r"^\*\s*'''(.+?)'''\s*-\s*(.+)$", section, flags=re.M)}
    if set(where) != set(GRAVES.values()):
        raise SystemExit(f"Paying Respects no longer lists exactly the {len(GRAVES)} graves in GRAVES")
    words = {w for name in GRAVES.values() for w in name.split()}
    sp = json.loads((rdomap / "data" / "singleplayer.json").read_text(encoding="utf-8"))
    order = [loc["text"].removeprefix("sp_grave_") for c in sp if c["key"] == "sp_graves" for loc in c["locations"]]
    head, markers = load(packs, "graves")
    if len(order) != len(markers):
        raise SystemExit("graves: RDOMap and the pack disagree on the number of graves")
    out = []
    for m, key in zip(markers, order):  # import_rdr2_story_collectibles.py numbers graves in RDOMap's order
        sentences = re.split(r"(?<=\.)\s+", where[GRAVES[key]])
        note = " ".join(x for x in sentences if not any(re.search(rf"\b{re.escape(w)}\b", x) for w in words))
        if key in ("hm", "ls"):
            note += " Two graves lie together here; visit both."
        out.append(with_note(m, note, None))  # no link: the wiki page names everyone
    save(packs, "graves", head, out, f'"Paying Respects", revision {rev}, locations only')


ONLINE = Path("rdr2") / "online" / "markers"
# Marker names that differ from the wiki's page title.
TOWN_PAGES = {"Emerald Ranch Station": "Emerald Station"}


def town_notes(names: list[str], cache: Path | None) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """name -> ("City in Bayou Nwa, Lemoyne", wiki link), from each town page's infobox."""
    out, revs = {}, []
    for name in names:
        page = TOWN_PAGES.get(name, name)
        text, rev = wiki(page, cache)
        revs.append(f"{page} ({rev})")
        box = dict(re.findall(r"^\|\s*(type|region|territory)\s*=\s*(.*)$", text[:4000], flags=re.M))
        kind = plain(re.sub(r"<small>.*?</small>|<br\s*/?>", "", box.get("type", "Settlement"))).strip()
        state = re.match(r"\[\[([^\]|]+)", box.get("territory", ""))
        region = plain(box.get("region", ""))
        place = ", ".join(p for p in (region, state.group(1) if state else "") if p)
        out[name] = (f"{kind[0].upper()}{kind[1:]} in {place}." if place else f"{kind}.", page_link(page))
    return out, revs


def settlements(packs: Path, cache: Path | None) -> None:
    head, markers = load(packs, "settlements")
    notes, revs = town_notes([m["name"] for m in markers], cache)
    save(packs, "settlements", head, [with_note(m, *notes[m["name"]]) for m in markers], "town pages " + ", ".join(revs))


def fast_travel(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("Fast Travel", cache)
    online = text[text.index("== Red Dead Online"):]
    extras = re.search(r"plus two additional points at \[\[([^\]|]+)\]\] and \[\[([^\]|]+)\]\]", online)
    extra = set(extras.groups()) if extras else set()
    head, markers = load(packs, "fast_travel", ONLINE)
    notes, revs = town_notes([m["name"] for m in markers], cache)
    out = []
    for m in markers:
        town, link = notes[m["name"]]
        more = (" One of the two posts Online adds to Story mode's stagecoach stops." if m["name"] in extra
                else " Where the stagecoach stop is in Story mode.")
        out.append(with_note(m, f"Fast travel post. {town}{more} The fare depends on the distance.", link))
    save(packs, "fast_travel", head, out, f'"Fast Travel" ({rev}), town pages ' + ", ".join(revs), ONLINE)


def flowers(packs: Path, cache: Path | None) -> None:
    text, rev = wiki("American Wild Flowers", cache)
    desc = {}
    for cells in table_rows(text[text.index("{|"):]):
        if len(cells) >= 2:
            desc[plain(cells[0])] = plain(re.split(r"<br\s*/?>", cells[1])[0])
    head, markers = load(packs, "flower", ONLINE)
    out = []
    for m in markers:
        species, rest = desc.get(m["name"], ""), m.get("notes", "")
        if species and not rest.startswith(species):  # the import's own notes (night-only, bush, tool) follow
            m = {**m, "notes": f"{species} {rest}".strip()}
        out.append(m)
    save(packs, "flower", head, out, f'"American Wild Flowers", revision {rev}', ONLINE)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rdomap", type=Path)
    ap.add_argument("packs", type=Path)
    ap.add_argument("--cache", type=Path, help="keep fetched wiki pages here and reuse them")
    args = ap.parse_args()
    orchids(args.rdomap, args.packs)
    legendary_animals(args.packs, args.cache)
    legendary_fish(args.packs, args.cache)
    rock_carvings(args.packs, args.cache)
    dinosaur_bones(args.packs, args.cache)
    dreamcatchers(args.packs, args.cache)
    cigarette_cards(args.rdomap, args.packs, args.cache)
    graves(args.rdomap, args.packs, args.cache)
    settlements(args.packs, args.cache)
    # Online markers come from import_jeanropke.py; run this after it too.
    fast_travel(args.packs, args.cache)
    flowers(args.packs, args.cache)


if __name__ == "__main__":
    main()
