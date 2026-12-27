import io
import json
import math
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from cairn.app import create_app
from cairn.auth import AuthStore
from cairn.packs import PackError, PackStore, load_game, seed_packs

REPO_PACKS = Path(__file__).resolve().parent.parent / "packs"

# A stand-in second game shaped like a farming sim: several location maps,
# each a single image, rather than one big tiled world map.
GAME = {
    "format": 1,
    "id": "valley",
    "name": "Valley Game",
    "platforms": {"steam": {"app_id": 1}},
    "maps": [
        {"id": "farm", "name": "Farm", "image": {"url": "maps/farm.png", "width": 800, "height": 600}},
        {"id": "town", "name": "Town", "image": {"url": "https://example.invalid/town.png", "width": 400, "height": 400}},
    ],
}

MODE = {
    "id": "main",
    "name": "Main",
    "variant": {"label": "Season", "values": ["spring", "summer"]},
    "spoilers": {"label": "Year", "levels": [{"id": "y1", "name": "Year 1"}, {"id": "y2", "name": "Year 2"}, {"id": "y3", "name": "Year 3"}]},
    "categories": [
        {"id": "landmarks", "name": "Landmarks", "tracked": False},
        {"id": "forage", "name": "Forage", "expected_total": 5},
        {"id": "notes", "name": "Secret notes"},
    ],
}

MARKERS = {
    "landmarks": [{"id": "house", "name": "House", "pos": [-100, 100]}],
    "forage": [
        {"id": "leek", "name": "Leek", "pos": [-10, 10], "variant": "spring"},
        {"id": "daffodil", "name": "Daffodil", "map": "town", "pos": [-20, 20]},
    ],
    "notes": [{"id": "note-1", "name": "Note 1", "pos": [-30, 30]}],
}


STORY = {
    "name": "Story",
    "group": "Story",
    "sections": [
        {"id": "intro", "name": "Arrival", "items": [{"id": "move-in", "name": "Move in"}]},
        {"id": "year-2", "name": "Secret plot twist", "spoiler": "y2", "items": [
            {"id": "twist", "name": "The twist"},
            {"id": "finale", "name": "Grand finale", "spoiler": "y3", "notes": "Ends the story"},
        ]},
    ],
}


def write_game(root: Path, game=GAME, modes=None, checklists=None) -> Path:
    """modes: {mode_id: (mode_dict, markers_dict)}; checklists: {mode_id: {list_id: dict}}"""
    d = root / game["id"]
    d.mkdir(parents=True)
    (d / "game.yaml").write_text(yaml.safe_dump(game))
    for mode_id, (mode, markers) in (modes if modes is not None else {"main": (MODE, MARKERS)}).items():
        md = d / mode_id
        (md / "markers").mkdir(parents=True)
        (md / "mode.yaml").write_text(yaml.safe_dump(mode))
        for cat, items in (markers or {}).items():
            (md / "markers" / f"{cat}.yaml").write_text(yaml.safe_dump(items))
    lists = checklists if checklists is not None else ({"main": {"story": STORY}} if modes is None else {})
    for mode_id, by_id in lists.items():
        (d / mode_id / "checklists").mkdir(exist_ok=True)
        for list_id, data in by_id.items():
            (d / mode_id / "checklists" / f"{list_id}.yaml").write_text(yaml.safe_dump(data))
    return d


@pytest.fixture
def packs(tmp_path):
    root = tmp_path / "packs"
    d = write_game(root)
    (d / "assets" / "maps").mkdir(parents=True)
    (d / "assets" / "maps" / "farm.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.txt").write_text("nope")
    # A checklist-only game: no maps and no marker categories.
    write_game(
        root,
        game={"format": 1, "id": "jrpg", "name": "Quest Game"},
        modes={"main": ({"id": "main", "name": "Main"}, {})},
        checklists={"main": {"quests": {"name": "Quests", "sections": [
            {"id": "act-1", "name": "Act 1", "items": [{"id": "q1", "name": "First quest"}]},
        ]}}},
    )
    return root


@pytest.fixture
def client(tmp_path, packs):
    return TestClient(create_app(packs, tmp_path / "cairn.db", editing=True))


BASE = "/api/games/valley/modes/main"


# ---- pack format ----

def test_shipped_packs_are_valid():
    store = PackStore(REPO_PACKS)
    rdr2 = store.games["rdr2"]
    assert set(rdr2.modes) == {"story", "online"}
    assert rdr2.platforms["steam"]["app_id"] == 1174180
    assert rdr2.modes["online"].previous_ids == ["rdr2-online"]


def test_markers_are_keyed_by_type_and_default_to_the_first_map(packs):
    mode = load_game(packs / "valley").modes["main"]
    assert set(mode.markers) == {
        "marker:landmarks/house", "marker:forage/leek", "marker:forage/daffodil", "marker:notes/note-1",
    }
    assert mode.markers["marker:forage/leek"].map == "farm"
    assert mode.markers["marker:forage/daffodil"].map == "town"
    assert {k for k in mode.tracked_keys() if k.startswith("marker:")} == {
        "marker:forage/leek", "marker:forage/daffodil", "marker:notes/note-1",
    }


def test_image_maps_use_pixel_bounds_and_resolve_asset_urls(client):
    maps = client.get(BASE).json()["maps"]
    farm, town = maps
    assert farm["kind"] == "image" and farm["bounds"] == [[-600, 0], [0, 800]]
    assert farm["url"] == "/api/games/valley/assets/maps/farm.png"
    assert town["url"] == "https://example.invalid/town.png"
    assert client.get(farm["url"]).content == b"\x89PNG fake"
    assert client.get("/api/games/valley/assets/../../secret.txt").status_code == 404
    assert client.get("/api/games/valley/assets/maps/missing.png").status_code == 404


def test_checklist_only_game(client):
    detail = client.get("/api/games/jrpg/modes/main").json()
    assert detail["maps"] == [] and detail["markers"] == [] and detail["categories"] == []
    assert detail["checklists"][0]["sections"][0]["items"][0]["key"] == "check:quests/q1"
    assert detail["spoilers"] is None
    s = client.put("/api/games/jrpg/modes/main/progress", json={"item": "check:quests/q1", "done": True}).json()
    assert (s["done"], s["total"], s["reveal"]) == (1, 1, None)


def test_mode_needs_categories_or_checklists(tmp_path):
    with pytest.raises(PackError, match="no categories and has no checklists"):
        load_game(write_game(tmp_path, modes={"main": ({"id": "main", "name": "Main"}, {})}))


def test_reports_every_problem_at_once(tmp_path):
    markers = {
        "forage": [
            {"id": "leek", "pos": [-1, 1]},
            {"id": "leek", "pos": [-2, 2]},
            {"id": "Bad Id", "pos": [-1, 1]},
            {"id": "nopos"},
            {"id": "odd", "pos": [-1, 1], "variant": "winter"},
            {"id": "lost", "pos": [-1, 1], "map": "mines"},
            {"id": "far", "pos": [-1, 9000]},
        ],
        "ghosts": [{"id": "boo", "pos": [-1, 1]}],
    }
    with pytest.raises(PackError) as exc:
        load_game(write_game(tmp_path, modes={"main": (MODE, markers)}))
    problems = " | ".join(exc.value.problems)
    for expected in (
        "duplicate id 'leek'", "invalid id 'Bad Id'", "pos must be", "unknown variant 'winter'",
        "unknown map 'mines'", "outside map 'farm'", "no category 'ghosts'",
    ):
        assert expected in problems


def test_checklist_items_inherit_their_section_spoiler_level(packs):
    mode = load_game(packs / "valley").modes["main"]
    items = mode.checklist_items()
    assert {k: i.spoiler for k, i in items.items()} == {
        "check:story/move-in": None, "check:story/twist": "y2", "check:story/finale": "y3",
    }
    assert mode.spoiler_ids() == ["y1", "y2", "y3"]


def test_checklist_problems_are_reported(tmp_path):
    bad = {"sections": [
        {"id": "a", "spoiler": "y9", "items": [{"id": "x"}, {"id": "Bad"}]},
        {"id": "b", "items": [{"id": "x"}, {"id": "y", "spoiler": "nope"}]},
        {"id": "a", "items": []},
    ]}
    with pytest.raises(PackError) as exc:
        load_game(write_game(tmp_path, checklists={"main": {"story": bad}}))
    problems = " | ".join(exc.value.problems)
    for expected in ("unknown spoiler level 'y9'", "invalid id 'Bad'", "duplicate id 'x'",
                     "unknown spoiler level 'nope'", "duplicate section id 'a'"):
        assert expected in problems


def test_unknown_format_version_is_rejected(tmp_path):
    with pytest.raises(PackError, match="format 2 is not supported"):
        load_game(write_game(tmp_path, game={**GAME, "format": 2}))


def test_markers_need_a_map(tmp_path):
    game = {"format": 1, "id": "valley", "name": "No maps"}
    with pytest.raises(PackError, match="no maps to place markers on"):
        load_game(write_game(tmp_path, game=game))


def test_ids_must_match_directories(tmp_path):
    d = write_game(tmp_path, modes={"main": ({**MODE, "id": "other"}, {})})
    with pytest.raises(PackError, match="must match its directory"):
        load_game(d)


# ---- progress ----

def test_progress_rolls_up_tracked_categories_only(client):
    r = client.get(BASE + "/progress").json()
    assert r["done"] == []
    # forage: 2 placed but 5 expected; notes: 1; landmarks untracked; story checklist: 3.
    assert r["summary"]["total"] == 9
    assert r["summary"]["checklists"]["story"] == {
        "done": 0, "total": 3, "sections": {"intro": {"done": 0, "total": 1}, "year-2": {"done": 0, "total": 2}},
    }
    assert r["summary"]["categories"]["forage"] == {"done": 0, "total": 5, "placed": 2}
    assert "landmarks" not in r["summary"]["categories"]

    s = client.put(BASE + "/progress", json={"item": "marker:forage/leek", "done": True}).json()
    assert s["done"] == 1 and s["categories"]["forage"]["done"] == 1
    assert client.get(BASE + "/progress").json()["done"] == ["marker:forage/leek"]

    s = client.put(BASE + "/progress", json={"item": "marker:forage/leek", "done": False}).json()
    assert s["done"] == 0


def test_cannot_mark_landmarks_or_unknown_items(client):
    for item in ("marker:landmarks/house", "marker:forage/nope", "forage/leek"):
        assert client.put(BASE + "/progress", json={"item": item, "done": True}).status_code == 400


def test_progress_is_per_profile_and_mode(client):
    client.put(BASE + "/progress?profile=alice", json={"item": "marker:notes/note-1", "done": True})
    assert client.get(BASE + "/progress?profile=bob").json()["done"] == []
    assert client.get(BASE + "/progress?profile=alice").json()["done"] == ["marker:notes/note-1"]
    assert client.get(BASE + "/progress?profile=../x").status_code == 422
    assert client.get("/api/games/jrpg/modes/main/progress?profile=alice").json()["done"] == []


def test_reset(client):
    client.put(BASE + "/progress", json={"item": "marker:notes/note-1", "done": True})
    client.put(BASE + "/settings", json={"reveal": "y3"})
    r = client.delete(BASE + "/progress").json()
    assert r["done"] == 0 and r["reveal"] == "y1"
    assert client.get(BASE + "/progress").json()["done"] == []


# ---- spoilers ----

def test_reveal_starts_at_the_first_level_and_can_be_set(client):
    assert client.get(BASE + "/progress").json()["reveal"] == "y1"
    assert client.put(BASE + "/settings", json={"reveal": "y2"}).json() == {"reveal": "y2"}
    assert client.get(BASE + "/progress").json()["reveal"] == "y2"
    assert client.put(BASE + "/settings", json={"reveal": "y9"}).status_code == 400
    # Per profile.
    assert client.get(BASE + "/progress?profile=other").json()["reveal"] == "y1"


def test_completing_an_item_reveals_up_to_its_level(client):
    r = client.put(BASE + "/progress", json={"item": "check:story/finale", "done": True}).json()
    assert r["reveal"] == "y3" and r["checklists"]["story"]["done"] == 1
    # Completing an earlier item never hides anything again.
    r = client.put(BASE + "/progress", json={"item": "check:story/twist", "done": True}).json()
    assert r["reveal"] == "y3"
    # Un-ticking does not hide either.
    r = client.put(BASE + "/progress", json={"item": "check:story/finale", "done": False}).json()
    assert r["reveal"] == "y3"
    # Lowering it by hand is allowed.
    assert client.put(BASE + "/settings", json={"reveal": "y1"}).json() == {"reveal": "y1"}


# ---- editing ----

def test_add_edit_delete_marker_round_trips_to_yaml(client, packs):
    r = client.post(BASE + "/markers", json={
        "category": "forage", "map": "town", "name": "Leek", "lat": -40, "lng": 5,
        "notes": "By the bridge", "variant": "summer",
    })
    assert r.status_code == 201
    created = r.json()
    assert created["key"] == "marker:forage/leek-2"  # "leek" already taken

    path = packs / "valley/main/markers/forage.yaml"
    on_disk = yaml.safe_load(path.read_text())
    assert on_disk[-1] == {
        "id": "leek-2", "name": "Leek", "map": "town", "pos": [-40, 5], "notes": "By the bridge", "variant": "summer",
    }
    # The default map is left implicit, and existing markers survive the rewrite.
    assert "map" not in on_disk[0]
    assert load_game(packs / "valley").modes["main"].markers["marker:forage/leek"].name == "Leek"

    r = client.patch(BASE + "/markers/forage/leek-2", json={"map": "farm", "lat": -500, "name": "Big leek"})
    assert r.status_code == 200 and r.json()["map"] == "farm" and r.json()["lat"] == -500

    r = client.patch(BASE + "/markers/forage/leek-2", json={"map": "town", "lat": -500})
    assert r.status_code == 400 and "outside" in r.json()["detail"]  # town is only 400 high

    assert client.delete(BASE + "/markers/forage/leek-2").status_code == 204
    assert "marker:forage/leek-2" not in load_game(packs / "valley").modes["main"].markers
    assert client.delete(BASE + "/markers/forage/leek-2").status_code == 404


def test_new_markers_go_on_the_first_map_by_default(client):
    r = client.post(BASE + "/markers", json={"category": "notes", "name": "Note 2", "lat": -1, "lng": 1})
    assert r.status_code == 201 and r.json()["map"] == "farm"


@pytest.mark.parametrize("path, body, msg", [
    (BASE, {"category": "nope", "name": "x", "lat": -1, "lng": 1}, "unknown category"),
    (BASE, {"category": "forage", "name": "x", "lat": 50, "lng": 1}, "outside the map"),
    (BASE, {"category": "forage", "name": "x", "lat": -1, "lng": 1, "variant": "fall"}, "unknown variant"),
    (BASE, {"category": "forage", "name": "x", "lat": -1, "lng": 1, "map": "mines"}, "unknown map"),
    ("/api/games/jrpg/modes/main", {"category": "quests", "name": "x", "lat": -1, "lng": 1}, "no maps"),
])
def test_rejects_bad_markers(client, path, body, msg):
    r = client.post(path + "/markers", json=body)
    assert r.status_code == 400 and msg in r.json()["detail"]


def test_editing_disabled_by_default(tmp_path, packs):
    c = TestClient(create_app(packs, tmp_path / "db.sqlite", editing=False))
    assert c.get("/api/config").json()["editing"] is False
    r = c.post(BASE + "/markers", json={"category": "forage", "name": "x", "lat": -1, "lng": 1})
    assert r.status_code == 403


# ---- install and upgrade ----

def _ids(path: Path) -> list[str]:
    return [m["id"] for m in yaml.safe_load(path.read_text())]


def test_seed_installs_new_games(tmp_path):
    seed = tmp_path / "seed"
    write_game(seed)
    write_game(seed, game={**GAME, "id": "other"})
    target = tmp_path / "data" / "packs"
    assert seed_packs(target, seed)["installed"] == ["other", "valley"]
    assert load_game(target / "valley").modes["main"].checklists
    # Nothing changed: a second start does nothing.
    assert seed_packs(target, seed) == {"installed": [], "updated": [], "kept": [], "removed": []}


def test_seed_brings_pack_updates_into_a_volume_seeded_by_an_older_image(tmp_path):
    """The reported bug: a volume seeded before checklists existed never got them."""
    target = tmp_path / "data" / "packs"
    old_seed, new_seed = tmp_path / "old", tmp_path / "new"
    old_mode = {k: v for k, v in MODE.items() if k != "spoilers"}
    write_game(old_seed, modes={"main": (old_mode, MARKERS)}, checklists={})
    shutil.copytree(old_seed / "valley", target / "valley")  # what the old image did; no install record

    write_game(new_seed)  # adds spoilers to mode.yaml and a checklist
    report = seed_packs(target, new_seed)
    assert "valley/main/checklists/story.yaml" in report["installed"]
    assert "valley/main/mode.yaml" in report["updated"]
    assert (target / "valley/main/mode.yaml.bak").exists()  # replaced without an install record
    mode = load_game(target / "valley").modes["main"]
    assert mode.spoiler_ids() == ["y1", "y2", "y3"] and "check:story/twist" in mode.checklist_items()


def test_seed_keeps_files_the_user_changed(tmp_path):
    seed, target = tmp_path / "seed", tmp_path / "data" / "packs"
    write_game(seed)
    seed_packs(target, seed)
    mode_file = target / "valley/main/mode.yaml"
    mode_file.write_text(mode_file.read_text().replace("name: Main", "name: My main"))

    (seed / "valley/main/mode.yaml").write_text(yaml.safe_dump({**MODE, "name": "Main v2"}))
    report = seed_packs(target, seed)
    assert report["kept"] == ["valley/main/mode.yaml"]
    assert "My main" in mode_file.read_text()
    # Still theirs on the next start too.
    assert seed_packs(target, seed)["kept"] == ["valley/main/mode.yaml"]


def test_seed_removes_files_the_bundle_dropped_unless_changed(tmp_path):
    seed, target = tmp_path / "seed", tmp_path / "data" / "packs"
    extra = {"name": "Extra", "sections": [{"id": "s", "items": [{"id": "a"}]}]}
    write_game(seed, checklists={"main": {"story": STORY, "extra": extra, "mine": extra}})
    seed_packs(target, seed)
    mine = target / "valley/main/checklists/mine.yaml"
    mine.write_text(mine.read_text().replace("Extra", "My extra"))
    # The next bundle drops both lists: the untouched one goes, the edited one stays.
    shutil.rmtree(seed)
    write_game(seed)
    report = seed_packs(target, seed)
    assert report["removed"] == ["valley/main/checklists/extra.yaml"]
    assert not (target / "valley/main/checklists/extra.yaml").exists() and mine.exists()
    assert any("mine.yaml" in k for k in report["kept"])


def test_checklist_previous_ids_move_saved_progress(tmp_path):
    """A checklist split into others keeps its players' ticks, unticks and notes."""
    one = {"name": "All", "sections": [{"id": "s", "items": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}]}
    write_game(tmp_path / "v1", checklists={"main": {"story": STORY, "all": one}})
    db = tmp_path / "db.sqlite"
    c = TestClient(create_app(tmp_path / "v1", db))
    c.put(BASE + "/progress", json={"item": "check:all/a", "done": True})
    c.put(BASE + "/progress", json={"item": "check:all/b", "done": True})
    c.put(BASE + "/progress", json={"item": "check:all/b", "done": False})
    c.put(BASE + "/notes", json={"item": "check:all/c", "text": "later"})
    first = {"name": "First", "previous_ids": ["all"], "sections": [{"id": "s", "items": [{"id": "a"}, {"id": "b"}]}]}
    second = {"name": "Second", "previous_ids": ["all"], "sections": [{"id": "s", "items": [{"id": "c"}]}]}
    write_game(tmp_path / "v2", checklists={"main": {"story": STORY, "first": first, "second": second}})
    c = TestClient(create_app(tmp_path / "v2", db))
    p = c.get(BASE + "/progress").json()
    assert "check:first/a" in p["done"] and "check:first/b" not in p["done"]
    assert p["notes"] == {"check:second/c": "later"}
    with sqlite3.connect(db) as conn:  # the untick moved too, so sync still leaves it alone
        assert conn.execute("SELECT item FROM dismissed").fetchall() == [("check:first/b",)]
    # A previous id may not be a live checklist of the mode.
    bad = {**first, "previous_ids": ["story"]}
    with pytest.raises(PackError, match="previous id 'story'"):
        load_game(write_game(tmp_path / "bad", checklists={"main": {"story": STORY, "first": bad}}))


def test_seed_merges_marker_files(tmp_path):
    seed, target = tmp_path / "seed", tmp_path / "data" / "packs"
    write_game(seed)
    seed_packs(target, seed)
    notes = target / "valley/main/markers/notes.yaml"
    # The user deletes the bundled note-1 and places their own marker.
    notes.write_text(yaml.safe_dump([{"id": "mine", "name": "Mine", "pos": [-5, 5]}]))

    # A new image adds note-2.
    (seed / "valley/main/markers/notes.yaml").write_text(yaml.safe_dump(
        MARKERS["notes"] + [{"id": "note-2", "name": "Note 2", "pos": [-40, 40]}]
    ))
    report = seed_packs(target, seed)
    assert report["updated"] == ["valley/main/markers/notes.yaml (+1 markers)"]
    assert _ids(notes) == ["mine", "note-2"]  # user's kept, new one added, deleted one not restored
    load_game(target / "valley")  # still valid


def test_seed_replaces_marker_files_the_user_has_not_changed(tmp_path):
    """New notes on existing bundled markers reach a volume where nobody edited that file."""
    seed, target = tmp_path / "seed", tmp_path / "data" / "packs"
    write_game(seed)
    seed_packs(target, seed)
    notes = target / "valley/main/markers/notes.yaml"

    updated = [{**m, "notes": "Look behind the barn."} for m in MARKERS["notes"]]
    (seed / "valley/main/markers/notes.yaml").write_text(yaml.safe_dump(updated))
    report = seed_packs(target, seed)
    assert report["updated"] == ["valley/main/markers/notes.yaml"]
    assert [m.get("notes") for m in yaml.safe_load(notes.read_text())] == ["Look behind the barn."] * len(updated)
    assert seed_packs(target, seed) == {"installed": [], "updated": [], "kept": [], "removed": []}


def test_seeding_on_startup(tmp_path, monkeypatch):
    write_game(tmp_path / "seed")
    monkeypatch.setenv("CAIRN_SEED_PACKS_DIR", str(tmp_path / "seed"))
    c = TestClient(create_app(tmp_path / "data" / "packs", tmp_path / "data" / "c.db"))
    assert c.get("/api/health").json() == {"status": "ok", "games": 1, "modes": 1}


def test_upgrade_from_pre_game_layout(tmp_path, monkeypatch):
    """A data volume from the first release: flat packs and the old progress table."""
    data = tmp_path / "data"
    old = data / "packs" / "valley-old"
    (old / "markers").mkdir(parents=True)
    (old / "pack.yaml").write_text(yaml.safe_dump({"id": "valley-old", "game": "Valley"}))
    (old / "markers" / "notes.yaml").write_text(yaml.safe_dump([
        {"id": "note-1", "name": "Note 1", "pos": [-30, 30]},          # also in the new pack
        {"id": "my-note", "name": "Placed by me", "pos": [-50, 60]},   # only in the old one
    ]))
    db = sqlite3.connect(data / "cairn.db")
    db.execute("CREATE TABLE found (profile TEXT, pack TEXT, marker TEXT, found_at TEXT,"
               " PRIMARY KEY (profile, pack, marker))")
    db.executemany("INSERT INTO found VALUES (?, ?, ?, '2026-11-30T00:00:00Z')", [
        ("default", "valley-old", "notes/note-1"),
        ("default", "valley-old", "notes/my-note"),
        ("default", "gone", "x/y"),
    ])
    db.commit()
    db.close()

    seed = tmp_path / "seed"
    write_game(seed, modes={"main": ({**MODE, "previous_ids": ["valley-old"]}, MARKERS)})
    monkeypatch.setenv("CAIRN_SEED_PACKS_DIR", str(seed))
    c = TestClient(create_app(data / "packs", data / "cairn.db", editing=True))

    markers = {m["key"]: m for m in c.get(BASE).json()["markers"]}
    assert markers["marker:notes/my-note"]["name"] == "Placed by me"
    assert c.get(BASE + "/progress").json()["done"] == ["marker:notes/my-note", "marker:notes/note-1"]
    assert (data / "packs" / ".legacy" / "valley-old.merged").is_dir()
    db = sqlite3.connect(data / "cairn.db")
    assert db.execute("SELECT count(*) FROM found_v0").fetchone()[0] == 3
    db.close()

    # A restart does not merge again: a marker deleted after the upgrade stays deleted.
    assert c.delete(BASE + "/markers/notes/my-note").status_code == 204
    c2 = TestClient(create_app(data / "packs", data / "cairn.db"))
    assert "marker:notes/my-note" not in {m["key"] for m in c2.get(BASE).json()["markers"]}


def test_serves_ui(client):
    assert "<title>Cairn</title>" in client.get("/").text
    assert client.get("/app.js").status_code == 200
    assert client.get("/api/games").json() == [
        {"id": "jrpg", "name": "Quest Game", "modes": [{"id": "main", "name": "Main"}], "steam_app_id": None},
        {"id": "valley", "name": "Valley Game", "modes": [{"id": "main", "name": "Main"}], "steam_app_id": 1},
    ]
    # The game picker shows each mode's progress for this profile.
    overview = client.get("/api/overview").json()
    assert set(overview) == {"jrpg/main", "valley/main"}
    assert overview["valley/main"]["done"] == 0 and overview["valley/main"]["total"] > 0


def test_a_save_fact_ticks_one_entry_and_one_pin_at_most(tmp_path):
    game = {**GAME, "platforms": {"save": {"format": "stardew"}}}
    markers = {**MARKERS, "forage": [{**MARKERS["forage"][0], "save": "fish:1"}, MARKERS["forage"][1]]}
    story = {**STORY, "sections": [{"id": "intro", "name": "Arrival", "items": [{"id": "move-in", "name": "Move in", "save": "fish:1"}]}]}
    mode = load_game(write_game(tmp_path / "ok", game=game, modes={"main": (MODE, markers)},
                                checklists={"main": {"story": story}})).modes["main"]
    assert [x.key for x in mode.save_links()["fish:1"]] == ["check:story/move-in", "marker:forage/leek"]
    two_pins = {**markers, "notes": [{**MARKERS["notes"][0], "save": "fish:1"}]}
    two_entries = {**story, "sections": [{"id": "intro", "name": "Arrival", "items": [
        {"id": "a", "save": "fish:1"}, {"id": "b", "save": "fish:1"}]}]}
    for bad_markers, bad_story in ((two_pins, story), (markers, two_entries)):
        with pytest.raises(PackError, match="save fact 'fish:1' is on both"):
            load_game(write_game(tmp_path / str(id(bad_markers)) / str(id(bad_story)), game=game,
                                 modes={"main": (MODE, bad_markers)}, checklists={"main": {"story": bad_story}}))


# ---- needs: entries done by a count ----

GOALS = {
    "name": "Goals",
    "sections": [{"id": "all", "name": "All", "items": [
        {"id": "forager", "name": "Find any 2 forage", "needs": {"of": "category:forage", "count": 2}},
        {"id": "reader", "name": "Read every note", "needs": {"of": "category:notes"}},
        {"id": "story", "name": "Finish the story", "needs": {"of": ["check:story/finale"]}},
        {"id": "half", "name": "Half the story", "needs": {"of": "checklist:story", "count": 2}},
        {"id": "bath", "name": "Take a bath"},
    ]}],
}


@pytest.fixture
def goals(tmp_path):
    write_game(tmp_path / "packs", checklists={"main": {"story": STORY, "goals": GOALS}})
    return TestClient(create_app(tmp_path / "packs", tmp_path / "g.db"))


def test_needs_entries_are_done_while_their_count_is_met(goals):
    tick = lambda key, done=True: goals.put(BASE + "/progress", json={"item": key, "done": done}).json()
    s = tick("marker:forage/leek")
    assert s["needs"]["check:goals/forager"] == {"have": 1, "want": 2, "ticked": False}
    assert s["checklists"]["goals"]["done"] == 0
    s = tick("marker:forage/daffodil")
    assert s["needs"]["check:goals/forager"]["have"] == 2 and s["checklists"]["goals"]["done"] == 1
    tick("marker:notes/note-1")
    tick("check:story/move-in")
    tick("check:story/twist")
    done = set(goals.get(BASE + "/progress").json()["done"])
    assert {"check:goals/forager", "check:goals/reader", "check:goals/half"} <= done
    assert "check:goals/story" not in done
    # Worked out each time, not stored: unticking what it counts unticks it again.
    tick("marker:forage/leek", False)
    assert "check:goals/forager" not in goals.get(BASE + "/progress").json()["done"]
    # Ticking by hand still works, and counts while the target isn't met.
    s = tick("check:goals/story")
    assert s["needs"]["check:goals/story"] == {"have": 0, "want": 1, "ticked": True}
    assert "check:goals/story" in goals.get(BASE + "/progress").json()["done"]
    csv = goals.get(BASE + "/export.csv").text
    assert "Read every note,yes,," in csv and "Find any 2 forage,no," in csv
    lists = {cl["id"]: cl for cl in goals.get(BASE).json()["checklists"]}
    items = {i["id"]: i for i in lists["goals"]["sections"][0]["items"]}
    assert items["forager"]["needs"] == {"count": 2, "of": 2} and items["bath"]["needs"] is None


def test_needs_problems_are_reported(tmp_path):
    bad = {"sections": [{"id": "s", "items": [
        {"id": "a", "needs": {"of": "category:landmarks"}},
        {"id": "b", "needs": {"of": "checklist:nope"}},
        {"id": "c", "needs": {"of": ["check:story/nope"]}},
        {"id": "d", "needs": {"of": "category:forage", "count": 4}},
        {"id": "e", "needs": {"of": ["check:bad/e"]}},
        {"id": "f", "needs": {"of": ["check:bad/g"]}},
        {"id": "g", "needs": {"of": "category:notes"}},
        {"id": "h", "needs": "category:notes"},
    ]}]}
    with pytest.raises(PackError) as exc:
        load_game(write_game(tmp_path, checklists={"main": {"story": STORY, "bad": bad}}))
    problems = " | ".join(exc.value.problems)
    for expected in ("a needs: 'of' must be checklist:<id>, category:<tracked category id>",
                     "b needs: 'of' must be", "c needs unknown item 'check:story/nope'",
                     "d needs: count must be a whole number from 1 to 2", "e needs itself",
                     "f needs an entry that has needs itself", "h needs must be a mapping"):
        assert expected in problems


# ---- Steam achievement sync ----

ACHIEVEMENTS = {
    "name": "Achievements",
    "sections": [{"id": "all", "name": "Achievements", "items": [
        {"id": "first", "name": "First steps", "steam": "ACH_1", "implies": ["check:story/move-in"]},
        {"id": "finale", "name": "The end", "steam": "ACH_2", "secret": True, "spoiler": "y3"},
        {"id": "manual", "name": "Not on Steam"},
    ]}],
}
STEAM_ID = "76561190000000001"


class FakeSteam:
    def __init__(self, unlocked=None, error=None):
        self.unlocked, self.error, self.calls = unlocked or {}, error, []

    def __call__(self, app_id, steam_id, key):
        self.calls.append((app_id, steam_id, key))
        if self.error:
            from cairn.steam import SteamError
            raise SteamError(self.error)
        return self.unlocked


@pytest.fixture
def steam_app(tmp_path):
    write_game(tmp_path / "packs", checklists={"main": {"story": STORY, "achievements": ACHIEVEMENTS}})
    fake = FakeSteam({"ACH_1": 1700000000, "OTHER": 1})
    c = TestClient(create_app(tmp_path / "packs", tmp_path / "c.db", steam_key="k3y", steam_fetch=fake, sync_hours=0))
    return c, fake


def test_steam_fields_load_and_are_validated(tmp_path, steam_app):
    c, _ = steam_app
    lists = {cl["id"]: cl for cl in c.get(BASE).json()["checklists"]}
    items = {i["id"]: i for i in lists["achievements"]["sections"][0]["items"]}
    assert items["first"]["steam"] == "ACH_1" and items["finale"]["secret"] is True
    bad = {"sections": [{"id": "s", "items": [
        {"id": "a", "steam": "X", "implies": ["check:story/nope"]},
        {"id": "b", "steam": "X"},
    ]}]}
    with pytest.raises(PackError) as exc:
        load_game(write_game(tmp_path / "bad", checklists={"main": {"story": STORY, "ach": bad}}))
    problems = " | ".join(exc.value.problems)
    assert "implies unknown item 'check:story/nope'" in problems and "steam achievement 'X' is on both" in problems


def test_profile_steam_id(steam_app):
    c, _ = steam_app
    assert c.get("/api/profile").json() == {"steam_id": None}
    assert c.put("/api/profile", json={"steam_id": "123"}).status_code == 400
    assert c.put("/api/profile", json={"steam_id": STEAM_ID}).json() == {"steam_id": STEAM_ID}
    assert c.get("/api/profile").json() == {"steam_id": STEAM_ID}
    assert c.get("/api/profile?profile=other").json() == {"steam_id": None}
    assert c.put("/api/profile", json={"steam_id": None}).json() == {"steam_id": None}


def test_sync_needs_key_steam_id_and_linked_achievements(tmp_path, steam_app):
    c, _ = steam_app
    assert "link a Steam ID" in c.post(BASE + "/sync/steam").json()["detail"]
    no_key = TestClient(create_app(tmp_path / "packs", tmp_path / "c2.db", steam_key="", sync_hours=0))
    no_key.put("/api/profile", json={"steam_id": STEAM_ID})
    assert "STEAM_API_KEY" in no_key.post(BASE + "/sync/steam").json()["detail"]
    assert c.get("/api/config").json()["steam"] is True and no_key.get("/api/config").json()["steam"] is False

    # A mode with no linked achievements cannot sync.
    write_game(tmp_path / "plain")  # story checklist only
    plain = TestClient(create_app(tmp_path / "plain", tmp_path / "c3.db", steam_key="k", sync_hours=0))
    plain.put("/api/profile", json={"steam_id": STEAM_ID})
    assert "no Steam achievements" in plain.post(BASE + "/sync/steam").json()["detail"]
    assert plain.get(BASE + "/progress").json()["steam"]["available"] is False


def test_sync_ticks_linked_items_and_what_they_imply(steam_app):
    c, fake = steam_app
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    r = c.post(BASE + "/sync/steam").json()
    assert fake.calls == [(1, STEAM_ID, "k3y")]
    assert r["unlocked"] == 1 and r["linked"] == 2
    assert r["added"] == ["check:achievements/first", "check:story/move-in"]
    p = c.get(BASE + "/progress").json()
    assert p["sources"] == {"check:achievements/first": "steam", "check:story/move-in": "steam"}
    assert p["steam"]["available"] is True and p["steam"]["last_sync"]["added"] == 2
    # Running it again changes nothing.
    assert c.post(BASE + "/sync/steam").json()["added"] == []


def test_sync_respects_the_players_unticks(steam_app):
    c, _ = steam_app
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    c.post(BASE + "/sync/steam")
    c.put(BASE + "/progress", json={"item": "check:story/move-in", "done": False})
    assert c.post(BASE + "/sync/steam").json()["added"] == []
    assert "check:story/move-in" not in c.get(BASE + "/progress").json()["done"]
    # Ticking it again by hand lifts the dismissal; it is then the player's own tick.
    c.put(BASE + "/progress", json={"item": "check:story/move-in", "done": True})
    assert "check:story/move-in" not in c.get(BASE + "/progress").json()["sources"]


def test_sync_never_unticks(steam_app):
    c, fake = steam_app
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    c.put(BASE + "/progress", json={"item": "check:achievements/manual", "done": True})
    c.post(BASE + "/sync/steam")
    fake.unlocked = {}
    c.post(BASE + "/sync/steam")
    done = c.get(BASE + "/progress").json()["done"]
    assert {"check:achievements/manual", "check:achievements/first"} <= set(done)


def test_sync_raises_the_reveal_level(steam_app):
    c, fake = steam_app
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    fake.unlocked = {"ACH_2": 1}
    assert c.post(BASE + "/sync/steam").json()["reveal"] == "y3"


def test_steam_errors_are_reported(tmp_path, caplog):
    write_game(tmp_path / "packs", checklists={"main": {"story": STORY, "achievements": ACHIEVEMENTS}})
    fake = FakeSteam(error="Profile is not public")
    c = TestClient(create_app(tmp_path / "packs", tmp_path / "c.db", steam_key="k", steam_fetch=fake, sync_hours=0))
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    with caplog.at_level("WARNING", logger="cairn"):
        r = c.post(BASE + "/sync/steam")
    assert r.status_code == 424 and r.json()["detail"] == "Profile is not public"
    assert "Steam sync default valley/main failed: Profile is not public" in caplog.text


def test_progress_schema_upgrade_adds_sources(tmp_path, packs):
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.executescript("""
        CREATE TABLE done (profile TEXT, game TEXT, mode TEXT, item TEXT, done_at TEXT,
                           PRIMARY KEY (profile, game, mode, item));
        INSERT INTO done VALUES ('default', 'valley', 'main', 'marker:notes/note-1', '2026-11-30T00:00:00Z');
        PRAGMA user_version = 1;
    """)
    conn.close()
    c = TestClient(create_app(packs, db, sync_hours=0))
    p = c.get(BASE + "/progress").json()
    assert p["done"] == ["marker:notes/note-1"] and p["sources"] == {}


def test_background_sync_covers_linked_profiles(steam_app):
    c, fake = steam_app
    c.put("/api/profile?profile=alice", json={"steam_id": STEAM_ID})
    c.app.state.sync_everything()
    assert fake.calls == [(1, STEAM_ID, "k3y")]  # only alice is linked; one mode can sync
    assert "check:achievements/first" in c.get(BASE + "/progress?profile=alice").json()["done"]
    assert c.get(BASE + "/progress").json()["done"] == []


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_unlocked_parses_steam_replies(monkeypatch):
    from cairn import steam

    def ok(url, timeout):
        assert "appid=1174180" in url and "steamid=7656" in url and "key=k" in url
        return _Resp(json.dumps({"playerstats": {"success": True, "achievements": [
            {"apiname": "Achievement1", "achieved": 1, "unlocktime": 1700000000},
            {"apiname": "Achievement2", "achieved": 0, "unlocktime": 0},
        ]}}).encode())
    monkeypatch.setattr(steam.urllib.request, "urlopen", ok)
    assert steam.fetch_unlocked(1174180, STEAM_ID, "k") == {"Achievement1": 1700000000}

    def private(url, timeout):
        body = io.BytesIO(json.dumps({"playerstats": {"error": "Profile is not public", "success": False}}).encode())
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, body)
    monkeypatch.setattr(steam.urllib.request, "urlopen", private)
    with pytest.raises(steam.SteamError, match="Profile is not public"):
        steam.fetch_unlocked(1174180, STEAM_ID, "k")

    def bad_key(url, timeout):
        raise urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO(b"<html>"))
    monkeypatch.setattr(steam.urllib.request, "urlopen", bad_key)
    with pytest.raises(steam.SteamError, match="check the API key"):
        steam.fetch_unlocked(1174180, STEAM_ID, "k")


# ---- Sign in through Steam ----

PUBLIC = "https://cairn.test"
ADMIN = "76561190000000001"
FRIEND = "76561190000000002"
STRANGER = "76561190000000009"
COOKIE = "__Host-cairn_session"


def openid_params(steam_id, state, nonce=None, **override):
    nonce = nonce or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + secrets.token_hex(4)
    claimed = f"https://steamcommunity.com/openid/id/{steam_id}"
    params = {
        "state": state,
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "id_res",
        "openid.op_endpoint": "https://steamcommunity.com/openid/login",
        "openid.claimed_id": claimed,
        "openid.identity": claimed,
        "openid.return_to": f"{PUBLIC}/auth/steam/callback?state={state}",
        "openid.response_nonce": nonce,
        "openid.assoc_handle": "1234567890",
        "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle",
        "openid.sig": "c2lnbmF0dXJl",
    }
    params.update(override)
    return params


class FakeOpenID:
    def __init__(self, valid=True):
        self.valid, self.calls = valid, []

    def __call__(self, params):
        self.calls.append(params)
        return f"ns:http://specs.openid.net/auth/2.0\nis_valid:{'true' if self.valid else 'false'}\n"


def auth_app(packs, db, openid=None, **kw):
    kw.setdefault("users", [FRIEND])
    kw.setdefault("steam_key", "k")
    kw.setdefault("summary_fetch", lambda sid, key: {"name": f"Player {sid[-1]}", "avatar": "https://avatars.test/a.jpg"})
    return create_app(packs, db, editing=True, sync_hours=0, auth="steam", public_url=PUBLIC,
                      admins=[ADMIN], openid_ask=openid or FakeOpenID(), **kw)


@pytest.fixture
def signin(tmp_path, packs):
    openid = FakeOpenID()
    return auth_app(packs, tmp_path / "c.db", openid, steam_fetch=FakeSteam()), openid


def start_login(c):
    """Start a sign-in in this client; returns the state Steam will echo back."""
    r = c.get("/auth/steam/login", follow_redirects=False)
    assert r.status_code == 302
    return urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers["location"]).query)["openid.return_to"][0].split("state=")[1]


def callback(c, steam_id, state=None, **override):
    state = state if state is not None else start_login(c)
    return c.get("/auth/steam/callback", params=openid_params(steam_id, state, **override), follow_redirects=False)


def signed_in(app, steam_id):
    c = TestClient(app, base_url=PUBLIC)
    r = callback(c, steam_id)
    assert r.status_code == 303 and r.headers["location"] == "/", r.headers.get("location")
    return c


def error_code(r):
    assert r.status_code == 303
    return urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers["location"]).query)["signin_error"][0]


def test_sign_in_is_required_when_enabled(signin):
    app, _ = signin
    c = TestClient(app, base_url=PUBLIC)
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/config").json()["auth"] == "steam"
    assert c.get("/api/games").status_code == 401
    assert c.get(BASE + "/progress").status_code == 401
    assert c.get("/auth/me").json() == {"auth": "steam", "signed_in": False}
    r = c.get("/auth/steam/login", follow_redirects=False)
    assert r.headers["location"].startswith("https://steamcommunity.com/openid/login?")
    assert "openid.return_to=https%3A%2F%2Fcairn.test%2Fauth%2Fsteam%2Fcallback%3Fstate%3D" in r.headers["location"]
    state_cookie = r.headers["set-cookie"]
    assert state_cookie.startswith("__Host-cairn_state=") and "HttpOnly" in state_cookie and "Secure" in state_cookie


def test_sign_in_creates_a_session_and_profile(signin):
    app, openid = signin
    c = signed_in(app, FRIEND)
    assert openid.calls and openid.calls[0]["openid.claimed_id"].endswith(FRIEND)
    cookie = next(ck for ck in c.cookies.jar if ck.name == COOKIE)
    assert cookie.secure
    me = c.get("/auth/me").json()
    assert me == {"auth": "steam", "signed_in": True, "steam_id": FRIEND, "admin": False,
                  "name": "Player 2", "avatar": "https://avatars.test/a.jpg"}
    assert c.get("/api/profile").json() == {"steam_id": FRIEND}
    assert c.put("/api/profile", json={"steam_id": ADMIN}).status_code == 400


@pytest.mark.parametrize("override, code", [
    ({"openid.mode": "cancel"}, "cancelled"),
    ({"openid.op_endpoint": "https://evil.test/openid/login"}, "not_steam"),
    ({"openid.return_to": "https://evil.test/auth/steam/callback"}, "wrong_address"),
    ({"openid.claimed_id": "https://steamcommunity.com/openid/id/123"}, "bad_account"),
    ({"openid.claimed_id": f"https://steamcommunity.com/openid/id/{FRIEND}\n"}, "bad_account"),
    ({"openid.signed": "op_endpoint,claimed_id"}, "unsigned"),
    ({"openid.response_nonce": "2001-01-01T00:00:00Zold"}, "expired"),
])
def test_bad_sign_in_responses_are_refused(signin, override, code):
    app, openid = signin
    c = TestClient(app, base_url=PUBLIC)
    r = callback(c, FRIEND, **override)
    assert error_code(r) == code
    assert r.headers["location"] == f"/?signin_error={code}"  # only a code, never free text
    assert not openid.calls  # never trusted far enough to ask Steam
    assert c.get("/api/games").status_code == 401


def test_sign_in_must_finish_in_the_browser_that_started_it(signin):
    """Login CSRF: an attacker's own Steam response, opened in someone else's browser."""
    app, openid = signin
    attacker = TestClient(app, base_url=PUBLIC)
    state = start_login(attacker)
    victim = TestClient(app, base_url=PUBLIC)
    r = victim.get("/auth/steam/callback", params=openid_params(STRANGER, state), follow_redirects=False)
    assert error_code(r) == "state_mismatch" and not openid.calls
    # Even with a state of its own, the victim can't use a response bound to the attacker's state.
    start_login(victim)
    r = victim.get("/auth/steam/callback", params=openid_params(FRIEND, state), follow_redirects=False)
    assert error_code(r) == "state_mismatch"


def test_steam_must_confirm_and_responses_are_single_use(signin):
    app, openid = signin
    c = TestClient(app, base_url=PUBLIC)
    state = start_login(c)
    params = openid_params(FRIEND, state)
    openid.valid = False
    r = c.get("/auth/steam/callback", params=params, follow_redirects=False)
    assert error_code(r) == "not_confirmed"
    openid.valid = True
    c.cookies.set("__Host-cairn_state", state, domain="cairn.test", path="/")
    assert c.get("/auth/steam/callback", params=params, follow_redirects=False).headers["location"] == "/"
    c.cookies.set("__Host-cairn_state", state, domain="cairn.test", path="/")
    r = c.get("/auth/steam/callback", params=params, follow_redirects=False)  # replay
    assert error_code(r) == "replayed"


def test_only_listed_players_can_sign_in(tmp_path, packs):
    app = auth_app(packs, tmp_path / "c.db")
    stranger = TestClient(app, base_url=PUBLIC)
    assert error_code(callback(stranger, STRANGER)) == "not_allowed"
    assert stranger.get("/api/games").status_code == 401
    signed_in(app, FRIEND)  # listed in CAIRN_USERS
    signed_in(app, ADMIN)  # admins are always allowed
    open_app = auth_app(packs, tmp_path / "c2.db", users=["*"])
    signed_in(open_app, STRANGER)
    only_admins = auth_app(packs, tmp_path / "c3.db", users=[])
    assert error_code(callback(TestClient(only_admins, base_url=PUBLIC), FRIEND)) == "not_allowed"


def test_removing_a_player_from_the_list_ends_their_access(tmp_path, packs):
    db = tmp_path / "c.db"
    c = signed_in(auth_app(packs, db), FRIEND)
    sid = next(ck.value for ck in c.cookies.jar if ck.name == COOKIE)
    later = TestClient(auth_app(packs, db, users=[]), base_url=PUBLIC, cookies={COOKIE: sid})
    assert later.get("/api/games").status_code == 401
    assert later.get("/auth/me").json()["signed_in"] is False


def test_each_player_sees_only_their_own_progress(signin):
    app, _ = signin
    friend, admin = signed_in(app, FRIEND), signed_in(app, ADMIN)
    friend.put(BASE + "/progress", json={"item": "marker:notes/note-1", "done": True})
    assert friend.get(BASE + "/progress").json()["done"] == ["marker:notes/note-1"]
    assert admin.get(BASE + "/progress").json()["done"] == []
    assert admin.get(BASE + f"/progress?profile=steam-{FRIEND}").json()["done"] == []


def test_guard_cannot_be_sidestepped_with_a_root_path(tmp_path, packs):
    """Behind a proxy with --root-path the ASGI path carries the prefix; the guard
    must still see /api/... and an unguarded request must not become a user."""
    app = auth_app(packs, tmp_path / "c.db")
    c = TestClient(app, base_url=PUBLIC, root_path="/cairn")
    assert c.get("/cairn" + BASE + "/progress").status_code == 401
    assert c.get("/cairn/api/games").status_code == 401


def test_only_admins_edit_markers(signin):
    app, _ = signin
    friend, admin = signed_in(app, FRIEND), signed_in(app, ADMIN)
    body = {"category": "forage", "name": "Leek", "lat": -40, "lng": 5}
    assert friend.post(BASE + "/markers", json=body).status_code == 403
    assert admin.post(BASE + "/markers", json=body).status_code == 201


def test_logout_ends_the_session_server_side(signin):
    app, _ = signin
    c = signed_in(app, FRIEND)
    sid = next(ck.value for ck in c.cookies.jar if ck.name == COOKIE)
    assert c.post("/auth/logout").json() == {"signed_in": False}
    stolen = TestClient(app, base_url=PUBLIC, cookies={COOKIE: sid})
    assert stolen.get("/api/games").status_code == 401


def test_sessions_are_stored_hashed(tmp_path, packs):
    db = tmp_path / "c.db"
    c = signed_in(auth_app(packs, db), FRIEND)
    sid = next(ck.value for ck in c.cookies.jar if ck.name == COOKIE)
    stored = [r[0] for r in sqlite3.connect(db).execute("SELECT id FROM sessions")]
    assert sid not in stored and len(stored) == 1


@pytest.mark.parametrize("headers, status", [
    ({"Origin": "https://evil.test"}, 403),
    ({"Origin": "null"}, 403),
    ({"Sec-Fetch-Site": "cross-site"}, 403),
    ({"Sec-Fetch-Site": "same-site"}, 403),
    ({"Origin": PUBLIC, "Sec-Fetch-Site": "same-origin"}, 200),
    ({"Origin": "HTTPS://CAIRN.TEST"}, 200),
])
def test_cross_site_changes_are_refused(signin, headers, status):
    app, _ = signin
    c = signed_in(app, FRIEND)
    r = c.put(BASE + "/progress", json={"item": "marker:notes/note-1", "done": True}, headers=headers)
    assert r.status_code == status


def test_public_url_origin_is_normalised(tmp_path, packs):
    app = create_app(packs, tmp_path / "c.db", sync_hours=0, auth="steam", public_url="https://CAIRN.test:443",
                     admins=[ADMIN], openid_ask=FakeOpenID(), steam_key="")
    c = TestClient(app, base_url=PUBLIC)
    state = start_login(c)
    params = openid_params(ADMIN, state, **{"openid.return_to": f"https://CAIRN.test:443/auth/steam/callback?state={state}"})
    assert c.get("/auth/steam/callback", params=params, follow_redirects=False).headers["location"] == "/"
    assert c.put(BASE + "/progress", json={"item": "marker:notes/note-1", "done": True},
                 headers={"Origin": PUBLIC}).status_code == 200


def test_owner_sign_in_takes_over_existing_progress(tmp_path, packs):
    db = tmp_path / "c.db"
    local = TestClient(create_app(packs, db, sync_hours=0))
    local.put(BASE + "/progress", json={"item": "marker:notes/note-1", "done": True})
    second_admin = "76561190000000003"
    app = create_app(packs, db, sync_hours=0, auth="steam", public_url=PUBLIC, admins=[ADMIN, second_admin],
                     users=[FRIEND], openid_ask=FakeOpenID(), steam_key="")
    assert signed_in(app, FRIEND).get(BASE + "/progress").json()["done"] == []
    assert signed_in(app, second_admin).get(BASE + "/progress").json()["done"] == []  # only the first admin
    assert signed_in(app, ADMIN).get(BASE + "/progress").json()["done"] == ["marker:notes/note-1"]


def test_signed_in_players_sync_their_own_steam_account(tmp_path):
    write_game(tmp_path / "packs", checklists={"main": {"story": STORY, "achievements": ACHIEVEMENTS}})
    fake = FakeSteam({"ACH_1": 1})
    app = auth_app(tmp_path / "packs", tmp_path / "c.db", steam_fetch=fake, summary_fetch=lambda sid, key: {})
    friend = signed_in(app, FRIEND)
    r = friend.post(BASE + "/sync/steam", params={"profile": f"steam-{ADMIN}"})  # profile param is ignored
    assert r.status_code == 200 and fake.calls == [(1, FRIEND, "k")]
    assert "check:achievements/first" in friend.get(BASE + "/progress").json()["done"]
    assert signed_in(app, ADMIN).get(BASE + "/progress").json()["done"] == []
    fake.calls.clear()
    app.state.sync_everything()
    assert sorted(call[1] for call in fake.calls) == [ADMIN, FRIEND]


def test_sign_in_mode_needs_a_public_url(tmp_path, packs):
    with pytest.raises(ValueError, match="CAIRN_PUBLIC_URL"):
        create_app(packs, tmp_path / "c.db", auth="steam", public_url="")


def test_background_sync_skips_players_without_a_current_session(tmp_path):
    write_game(tmp_path / "packs", checklists={"main": {"story": STORY, "achievements": ACHIEVEMENTS}})
    fake = FakeSteam({"ACH_1": 1})
    app = auth_app(tmp_path / "packs", tmp_path / "c.db", steam_fetch=fake, users=["*"],
                   summary_fetch=lambda sid, key: {})
    signed_in(app, ADMIN)
    gone = signed_in(app, STRANGER)
    gone.post("/auth/logout")  # same as a session that expired
    app.state.sync_everything()
    assert [call[1] for call in fake.calls] == [ADMIN]


def test_responses_carry_cache_headers(signin):
    app, _ = signin
    c = TestClient(app, base_url=PUBLIC)
    assert c.get("/").headers["cache-control"] == "no-cache"
    assert c.get("/app.js").headers["cache-control"] == "no-cache"
    assert c.get("/api/config").headers["cache-control"] == "no-store"
    assert c.get("/auth/me").headers["cache-control"] == "no-store"
    assert c.get("/auth/steam/login", follow_redirects=False).headers["cache-control"] == "no-store"


def test_login_started_on_another_address_moves_to_the_public_one(signin):
    app, _ = signin
    lan = TestClient(app, base_url="http://192.168.1.10:8000")
    r = lan.get("/auth/steam/login", follow_redirects=False)
    assert r.headers["location"] == PUBLIC + "/auth/steam/login?hop=1" and "set-cookie" not in r.headers
    # Behind a proxy that keeps Host (TLS ends at the proxy, so Cairn sees http): no extra hop.
    proxied = TestClient(app, base_url="http://cairn.test")
    assert proxied.get("/auth/steam/login", follow_redirects=False).headers["location"].startswith(
        "https://steamcommunity.com/")
    # A proxy that rewrites Host but sends X-Forwarded-Host is recognised.
    rewritten = TestClient(app, base_url="http://cairn:8000")
    r = rewritten.get("/auth/steam/login", headers={"X-Forwarded-Host": "cairn.test"}, follow_redirects=False)
    assert r.headers["location"].startswith("https://steamcommunity.com/")
    # A proxy that rewrites Host with no forwarding header: one hop, then carry on (no loop).
    r = rewritten.get("/auth/steam/login?hop=1", follow_redirects=False)
    assert r.headers["location"].startswith("https://steamcommunity.com/")


def test_state_errors_say_why(signin):
    app, _ = signin
    from cairn.auth import AuthError
    accounts = AuthStore(":memory:")
    with pytest.raises(AuthError, match="no state cookie"):
        accounts.verify(openid_params(FRIEND, "abc"), PUBLIC, None, FakeOpenID())
    with pytest.raises(AuthError, match="does not match"):
        accounts.verify(openid_params(FRIEND, "abc"), PUBLIC, "xyz", FakeOpenID())


def test_ui_assets_get_versioned_urls(client):
    import hashlib
    import re as _re
    html = client.get("/").text
    js = _re.search(r'src="app\.js\?v=([0-9a-f]{12})"', html)
    css = _re.search(r'href="style\.css\?v=([0-9a-f]{12})"', html)
    assert js and css and js.group(1) == css.group(1)
    web = Path(__file__).resolve().parent.parent / "web"
    expected = hashlib.sha256((web / "app.js").read_bytes() + (web / "style.css").read_bytes()).hexdigest()[:12]
    assert js.group(1) == expected
    assert client.get(f"/app.js?v={js.group(1)}").status_code == 200
    assert client.get("/").headers["cache-control"] == "no-cache"


def test_icons_load_without_signing_in(signin):
    app, _ = signin
    c = TestClient(app, base_url=PUBLIC)
    for path in ("/favicon.ico", "/icons/cairn.svg", "/icons/logo-mark.svg", "/icons/favicon-32.png",
                 "/icons/apple-touch-icon.png", "/icons/cairn-512.png", "/site.webmanifest"):
        assert c.get(path).status_code == 200, path
    html = c.get("/").text
    assert 'rel="icon" href="icons/cairn.svg"' in html and 'rel="manifest"' in html


def test_jeanropke_rdr1_importer_builds_a_loadable_local_pack(tmp_path, monkeypatch):
    """The personal-use RDRMap importer, run offline from a cache of fake data files."""
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("import_jeanropke_rdr1", REPO_PACKS.parent / "tools" / "import_jeanropke_rdr1.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    cache = tmp_path / "cache"
    (cache / "data" / "undead").mkdir(parents=True)
    (cache / "locales").mkdir()
    (cache / "data" / "datasets.json").write_text(json.dumps({"datasets": [
        {"id": "treasures", "path": "data/treasures.json", "mode": "base"},
        {"id": "plants", "path": "data/plants.json", "mode": "base"},
        {"id": "undead_cemeteries", "path": "data/undead/cemeteries.json", "mode": "undead"},
        {"id": "brand_new", "path": "data/brand_new.json", "mode": "base"},
    ]}))
    (cache / "data" / "treasures.json").write_text(json.dumps([
        {"key": "treasure_1", "marker_color": "gold", "modes": ["base"],
         "markers": [{"key": "treasure_1", "x": 3214.5, "y": 2246.5, "z": 27.5}]}]))
    (cache / "data" / "plants.json").write_text(json.dumps([
        {"key": "red_sage", "marker_color": "green", "markers": [
            {"key": "red_sage_0001", "x": 100, "y": 200, "z": 1, "modes": ["base", "undead"], "i18nKey": "red_sage"},
            {"key": "red_sage_0001", "x": 110, "y": 210, "z": 1, "modes": ["base"], "i18nKey": "red_sage"}]}]))
    (cache / "data" / "undead" / "cemeteries.json").write_text(json.dumps([
        {"key": "cemeteries", "marker_color": "purple", "modes": ["undead"],
         "markers": [{"key": "cemeteries_blk", "x": 6000, "y": 1000, "z": 0}]}]))
    (cache / "locales" / "en.json").write_text(json.dumps({
        "base.treasure_1.name": "Rhodes' Gold", "base.treasure_1.desc": "Dig here.",
        "base.red_sage.name": "Red Sage", "undead.cemeteries_blk.name": "Blackwater"}))

    # RDRMap's save table, as its site serves it: page -> bundle -> save import script.
    (cache / "assets").mkdir()
    (cache / "index.html").write_text('<script src="./assets/index-AbC1.js"></script>')
    (cache / "assets" / "index-AbC1.js").write_text('import("./RdrSaveImportService-Xy_9.js")')
    table = {"base": {"entries": [{"key": "treasure_1", "kind": "treasure", "rank": 1}]},
             "undead": {"entries": [{"key": "undead_cemeteries_blk", "kind": "bit", "groupIndex": 12, "bit": 13},
                                    {"key": "undead_rescue_0", "kind": "deed_count", "deedKey": 418, "minimum": 1}]}}
    (cache / "assets" / "RdrSaveImportService-Xy_9.js").write_text(f"x=1,y=JSON.parse(`{json.dumps(table, separators=(',', ':'))}`),z=2")

    out = tmp_path / "volume"
    monkeypatch.setattr(sys, "argv", ["x", str(out), "--tiles-zoom", "0", "--cache", str(cache)])
    tool.main()

    game = load_game(out / "rdr1")
    assert sorted(game.maps) == ["undead", "world"]
    assert game.maps["world"].bounds == [[-5364, 0], [0, 7152]]
    story, undead = game.modes["story"], game.modes["undead-nightmare"]
    assert story.maps == ["world"] and undead.maps == ["undead"]
    treasure = story.markers["marker:treasures/treasure_1"]
    assert (treasure.name, treasure.lat, treasure.lng, treasure.notes) == ("Rhodes' Gold", -2246.5, 3214.5, "Dig here.")
    assert story.categories["treasures"].tracked and not story.categories["red_sage"].tracked
    # A repeated key gets a suffix; a plant in both modes lands in both.
    assert {"marker:red_sage/red_sage_0001", "marker:red_sage/red_sage_0001-2"} <= set(story.markers)
    assert "marker:red_sage/red_sage_0001" in undead.markers
    assert undead.markers["marker:cemeteries/cemeteries_blk"].name == "Blackwater"
    # Save links come from RDRMap's table; untracked categories (plants) get none. The bundled
    # Treasure Hunter rank 1 has the same fact: one entry and one pin may share it.
    assert treasure.save == "treasure:1"
    assert [x.key for x in story.save_links()["treasure:1"]] == ["check:challenges/treasure-hunter-1", treasure.key]
    # Icons for the pins, and a scale for "What's left near here".
    assert story.categories["treasures"].icon == "map" and story.categories["red_sage"].icon == "flower"
    assert game.maps["world"].metres_per_unit == 1.0
    icons = set(re.findall(r"^  ([a-z]+):", (REPO_PACKS.parent / "web" / "icons.js").read_text(), flags=re.M))
    assert {c[5] for c in tool.CATEGORIES.values()} <= icons
    assert undead.markers["marker:cemeteries/cemeteries_blk"].save == "bit:12:13"
    assert story.markers["marker:red_sage/red_sage_0001"].save is None
    # The bundled checklists come along.
    assert (out / "rdr1" / "story" / "checklists" / "story.yaml").is_file()

    # Map images: without Pillow (as in the Docker image) a run that would need them stops
    # before changing anything; one that has them keeps them and doesn't need Pillow.
    monkeypatch.setitem(sys.modules, "PIL", None)  # import PIL fails
    marker_file = out / "rdr1" / "story" / "markers" / "treasures.yaml"
    marker_file.write_text("[]\n")
    monkeypatch.setattr(sys, "argv", ["x", str(out), "--cache", str(cache)])
    with pytest.raises(SystemExit, match="needs Pillow"):
        tool.main()
    assert marker_file.read_text() == "[]\n"
    maps = out / "rdr1" / "assets" / "maps"
    maps.mkdir(parents=True)
    for m in ("base", "undead"):
        (maps / f"rdr1-{m}.jpg").write_bytes(b"jpeg")
    monkeypatch.setattr(tool, "stitch", lambda *a: pytest.fail("kept images must not be downloaded again"))
    tool.main()
    assert (maps / "rdr1-base.jpg").read_bytes() == b"jpeg" and marker_file.read_text() != "[]\n"
    monkeypatch.setattr(sys, "argv", ["x", str(out), "--cache", str(cache), "--retile"])
    with pytest.raises(SystemExit, match="needs Pillow"):
        tool.main()


# ---- save import (ADR 0003: only adds done marks) ----

def make_rdr1_save(key: bytes, missions: list[int], encrypt: bool = True, quests: list[int] | None = None,
                   extra: dict[str, bytes] | None = None) -> bytes:
    """A minimal Red Dead Redemption PC save in the real layout (docs/research/rdr1-save-format.md)."""
    import struct
    import zlib

    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    deeds = struct.pack("<II", 275, 0) + b"".join(
        struct.pack("<II", (m << 12) | 0x01, 3) + bytes(48) for m in missions
    ) + struct.pack("<II", (99 << 12) | 0x03, 3) + bytes(48)  # a done deed that is not a story mission
    slots = [6 if i in (quests or []) else 1 for i in range(200)]  # 6: done, 1: untouched
    quest_data = struct.pack("<II", 200, 0) + b"".join(struct.pack("<I", st) + bytes(44) for st in slots)
    blocks = [("gDeed", deeds), ("geLastMission", struct.pack("<I", max(missions or [0]))), ("gaQuestData", quest_data)]
    blocks += list((extra or {}).items())
    body = b"".join(struct.pack("<I", len(n)) + n.encode() + b"\x01" + struct.pack("<I", len(d)) + d for n, d in blocks)
    if encrypt:
        whole = len(body) // 16 * 16
        enc = body[:whole]
        for _ in range(16):
            e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
            enc = e.update(enc) + e.finalize()
        body = enc + body[whole:]
    head = bytearray(1344)
    head[32:40] = b"METAXTR\0"
    struct.pack_into("<HHI", head, 1336, 7, 0x7777 if encrypt else 0, len(blocks))
    data = bytearray(head + body)
    struct.pack_into("<II", data, 8, len(data) - 32, len(data) - 32)
    struct.pack_into("<I", data, 0, 1)
    struct.pack_into("<I", data, 4, zlib.crc32(bytes(data[32:])) & 0xFFFFFFFF)
    return bytes(data)


def test_rdr1_save_reader(monkeypatch):
    from cairn import saves

    key = bytes(range(32))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    assert saves.read_facts("rdr1", make_rdr1_save(key, [1, 2, 6])) == {"mission:1", "mission:2", "mission:6"}
    assert saves.read_facts("rdr1", make_rdr1_save(key, [3], encrypt=False)) == {"mission:3"}
    good = make_rdr1_save(key, [1])
    with pytest.raises(saves.SaveError, match="damaged"):
        saves.read_facts("rdr1", good[:-1])
    with pytest.raises(saves.SaveError, match="PC save"):
        saves.read_facts("rdr1", b"\x02" + good[1:])
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", bytes(32).hex())
    with pytest.raises(saves.SaveError, match="check CAIRN_RDR1_SAVE_KEY"):
        saves.read_facts("rdr1", good)
    monkeypatch.delenv("CAIRN_RDR1_SAVE_KEY")
    assert not saves.available("rdr1")


def test_save_import_endpoint(tmp_path, monkeypatch):
    key = bytes(range(32, 64))
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/rdr1/modes/story"
    save = make_rdr1_save(key, [1, 2, 3])
    # Not set up: no key on the server.
    assert "rdr1" not in c.get("/api/config").json()["saves"]
    assert c.post(base + "/sync/save", content=save).status_code == 400

    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    assert "rdr1" in c.get("/api/config").json()["saves"]
    # The player unticked mission 2 earlier; the import must not tick it again.
    first, second = "check:story/exodus-in-america", "check:story/new-friends-old-problems"
    c.put(base + "/progress", json={"item": second, "done": True})
    c.put(base + "/progress", json={"item": second, "done": False})
    r = c.post(base + "/sync/save", content=save)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["found"] == 3 and first in body["added"] and second not in body["added"]
    done = set(c.get(base + "/progress").json()["done"])
    assert first in done and second not in done
    # Nothing new the second time.
    assert c.post(base + "/sync/save", content=save).json()["added"] == []
    # A story save on the Undead Nightmare page has nothing for it.
    assert c.post("/api/games/rdr1/modes/undead-nightmare/sync/save", content=save).status_code == 400
    # Garbage and oversized uploads are refused.
    assert c.post(base + "/sync/save", content=b"not a save").status_code == 400
    assert c.post(base + "/sync/save", content=b"x" * (2 * 1024 * 1024 + 1)).status_code == 413


def test_save_links_without_a_save_format_do_not_stop_startup(tmp_path):
    """An update can bring save: links while the volume keeps the player's own game.yaml."""
    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "rdr1", packs / "rdr1")
    game_file = packs / "rdr1" / "game.yaml"
    game = yaml.safe_load(game_file.read_text())
    del game["platforms"]["save"]
    game_file.write_text(yaml.safe_dump(game))
    mode = load_game(packs / "rdr1").modes["story"]
    assert mode.save_items() and mode.save_format() is None
    c = TestClient(create_app(packs, tmp_path / "db.sqlite"))
    assert c.get("/api/games/rdr1/modes/story/progress").json()["save"]["set_up"] is False


def test_save_panel_says_why_import_is_off(tmp_path, monkeypatch):
    monkeypatch.delenv("CAIRN_RDR1_SAVE_KEY", raising=False)
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    save = c.get("/api/games/rdr1/modes/story/progress").json()["save"]
    assert save["available"] and not save["set_up"] and "CAIRN_RDR1_SAVE_KEY" in save["problem"]
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", "abc")
    assert "64 hex digits" in c.get("/api/games/rdr1/modes/story/progress").json()["save"]["problem"]
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", bytes(32).hex())
    save = c.get("/api/games/rdr1/modes/story/progress").json()["save"]
    assert save["set_up"] and save["problem"] is None


def test_undead_nightmare_saves_only_tick_undead_nightmare(tmp_path, monkeypatch):
    """RDR2ZOMBIESAVE files store missions like story saves; the file name keeps them apart."""
    key = bytes(range(64, 96))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    zombie = make_rdr1_save(key, [1])
    story, undead = "/api/games/rdr1/modes/story", "/api/games/rdr1/modes/undead-nightmare"
    # On the Story page it is refused, and nothing is ticked.
    r = c.post(story + "/sync/save", content=zombie, headers={"X-Save-Name": "RDR2ZOMBIESAVE0.SAV"})
    assert r.status_code == 400 and "Undead Nightmare" in r.json()["detail"]
    assert c.get(story + "/progress").json()["done"] == []
    # On the Undead Nightmare page it ticks the first mission.
    r = c.post(undead + "/sync/save", content=zombie, headers={"X-Save-Name": "RDR2ZOMBIESAVE0.SAV"})
    assert r.status_code == 200 and r.json()["added"] == ["check:missions/love-in-the-time-of-plague"]
    # A story save on the Undead Nightmare page is refused too.
    r = c.post(undead + "/sync/save", content=make_rdr1_save(key, [1, 2]), headers={"X-Save-Name": "RDR2SAVE0.SAV"})
    assert r.status_code == 400


def test_save_name_can_come_from_the_query_string(tmp_path, monkeypatch):
    """If a proxy drops X-Save-Name, the name in the URL still tells the modes apart."""
    key = bytes(range(96, 128))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    r = c.post("/api/games/rdr1/modes/undead-nightmare/sync/save?name=RDR2ZOMBIESAVE0.SAV",
               content=make_rdr1_save(key, [1]))
    assert r.status_code == 200 and r.json()["added"] == ["check:missions/love-in-the-time-of-plague"]
    r = c.post("/api/games/rdr1/modes/story/sync/save", content=make_rdr1_save(key, [9]),
               headers={"X-Save-Name": "RDR2ZOMBIESAVE1.SAV"})
    assert r.status_code == 400 and "RDR2ZOMBIESAVE1.SAV" in r.json()["detail"]


def make_rdr2_save(key: bytes, missions: dict[str, int], title: str = "(Autosave) Test (1.0%)",
                   items: dict[str, int] | None = None, collectables: dict[str | int, int] | None = None,
                   flags: list[int] | None = None, discovered: list[int] | None = None,
                   compendium: dict[int, int] | None = None, gangs: dict[int, int] | None = None,
                   stats: list[int] | None = None, objects: list[tuple[str, float, float]] | None = None) -> bytes:
    """A minimal Red Dead Redemption 2 PC save in the real layout (docs/research/rdr2-save-format.md):
    {mission id: state}, where 2 and above means finished, {carried item: count}, and
    {collectable name or hash: state}, where 1 is found and 2 turned in. compendium is
    {entry hash: discovered flag} in a plants-style list; gangs {gang hash: kill count}; stats,
    subject hashes with a stat of 1 in the stats table; objects, (model, world x, y) of objects
    kept in the world (an opened chest's strongbox)."""
    import struct

    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    from cairn.saves import (RDR2_COUNT, RDR2_DISCOVERED, RDR2_FLAG_KEY, RDR2_FLAG_VALUE, RDR2_INVENTORY_ITEM,
                             RDR2_ITEM, RDR2_KEY, RDR2_MISSIONS, RDR2_OBJECT_MODEL, RDR2_OBJECT_POS, RDR2_STATE,
                             joaat)

    holder, item, enum = 0x8ABD2499, 0x03A83D72, 0x178A6A5F

    def struct_def(size, fields):
        return struct.pack(">III", len(fields), size, 0) + b"".join(struct.pack(">IBBHI", *f) for f in fields)

    defs = [
        (holder, struct_def(32, [(0x3521B964, 6, 0, 8, 0), (0x100, 12, 0, 0, item), (RDR2_MISSIONS, 13, 0, 16, 1)])),
        (enum, struct.pack(">III", 0x01000006, 0, 0) + b"".join(struct.pack(">IIII", 0x1000 + v, 0, 0, v) for v in range(6))),
        (item, struct_def(12, [(0xE6E17F14, 11, 7, 0, 0), (0xE4BB5967, 14, 1, 4, enum), (0x4CA303AA, 6, 0, 8, 0)])),
        (RDR2_INVENTORY_ITEM, struct_def(48, [(0xD8CBE729, 31, 0, 8, 0), (RDR2_ITEM, 11, 7, 24, 0),
                                              (0x72F3252E, 6, 0, 28, 0), (RDR2_COUNT, 31, 0, 40, 0)])),
        (0x029A4C1D, struct_def(8, [(RDR2_KEY, 11, 7, 0, 0), (RDR2_STATE, 14, 1, 4, enum)])),
        (0x2439CA20, struct_def(16, [(RDR2_FLAG_VALUE, 6, 0, 8, 0), (RDR2_FLAG_KEY, 11, 7, 12, 0)])),
        (0xABB312BA, struct_def(40, [(0x100, 6, 0, 0, 0), (RDR2_DISCOVERED, 13, 0, 8, 0)])),
        (0x30BDF895, struct_def(8, [(0xE6E17F14, 11, 7, 0, 0), (0x1C495A94, 0, 0, 4, 0)])),
        (0x4DB6CA74, struct_def(56, [(0xE6E17F14, 11, 7, 0, 0), (0x5FC13848, 6, 0, 40, 0), (0x29521227, 6, 0, 44, 0),
                                     (0xC31E113A, 6, 0, 48, 0), (0x5EA4FBD2, 6, 0, 52, 0)])),
        (0x83125968, struct_def(12, [(0xD8D74974, 12, 0, 0, 0xD5A34B41), (0xB411FA7E, 5, 0, 8, 0)])),
        (0xB034FFFD, struct_def(128, [(0xCD0F138E, 5, 0, 0, 0), (RDR2_OBJECT_POS, 13, 0, 12, 0x30003),
                                      (RDR2_OBJECT_MODEL, 11, 0, 56, 0)])),
    ]
    head = 12 + 8 * len(defs)
    index, body = b"", b""
    for name, d in defs:
        index += struct.pack(">II", name, head + len(body))
        body += d
    psch = b"PSCH" + struct.pack(">II", head + len(body), len(defs)) + index + body
    records = b"".join(struct.pack(">III", joaat(m), s, 1000 + i) for i, (m, s) in enumerate(missions.items()))
    holder_data = bytearray(32)
    struct.pack_into(">IIHH", holder_data, 16, 2, 0, len(missions), len(missions))  # pointer to block 2, offset 0
    carried = b""
    for i, (name, count) in enumerate((items or {}).items()):
        rec = bytearray(48)
        struct.pack_into(">QI", rec, 8, i + 1, 0)
        struct.pack_into(">II", rec, 24, name if isinstance(name, int) else joaat(name), 0x409F50CB)
        struct.pack_into(">Q", rec, 40, count)
        carried += bytes(rec)
    found = b"".join(struct.pack(">II", k if isinstance(k, int) else joaat(k), v)
                     for k, v in (collectables or {}).items())
    flagged = b"".join(struct.pack(">QII", 0, 1, h) for h in flags or [])
    places = b"".join(struct.pack(">I", h) for h in discovered or []) + bytes(4)  # 4 bytes of padding first
    places = bytes(4) + places[:-4]
    disc_holder = bytearray(40)
    # Pointer to block 7 (the hash list), byte offset 4 in the top 12 bits, then the count.
    struct.pack_into(">IIHH", disc_holder, 8, 7 | (4 << 20), 0, len(discovered or []), len(discovered or []))
    plants = b"".join(struct.pack(">IB3x", h, v) for h, v in (compendium or {}).items())
    gang_rows = b""
    for h, kills in (gangs or {}).items():
        rec = bytearray(56)
        struct.pack_into(">I", rec, 0, h)
        struct.pack_into(">I", rec, 52, kills)
        gang_rows += bytes(rec)
    tail = 48 + len(records) + len(carried) + len(found) + len(flagged)
    stat_rows = b"".join(struct.pack(">IIi", 0x12345678, h, 1) for h in stats or [])
    kept = b""
    for model, x, y in objects or []:
        rec = bytearray(128)
        struct.pack_into(">fff", rec, 12, x, y, 40.0)
        struct.pack_into(">I", rec, 56, joaat(model))
        kept += bytes(rec)
    more = tail + 40 + len(places)
    psin = b"PSIN" + struct.pack(">I", more + len(plants) + len(gang_rows) + len(stat_rows) + len(kept)) \
        + b"p" * 8 + bytes(holder_data) + records + carried + found + flagged + bytes(disc_holder) + places \
        + plants + gang_rows + stat_rows + kept
    pmap = b"PMAP" + struct.pack(">IIIH6x", 24 + 176, 1, 0, 11) \
        + struct.pack(">IIII", holder, 16, 0, 32) + struct.pack(">IIII", item, 48, 0, len(records)) \
        + struct.pack(">IIII", RDR2_INVENTORY_ITEM, 48 + len(records), 0, len(carried)) \
        + struct.pack(">IIII", 0x029A4C1D, 48 + len(records) + len(carried), 0, len(found)) \
        + struct.pack(">IIII", 0x2439CA20, 48 + len(records) + len(carried) + len(found), 0, len(flagged)) \
        + struct.pack(">IIII", 0xABB312BA, tail, 0, 40) + struct.pack(">IIII", 6, tail + 40, 0, len(places)) \
        + struct.pack(">IIII", 0x30BDF895, more, 0, len(plants)) \
        + struct.pack(">IIII", 0x4DB6CA74, more + len(plants), 0, len(gang_rows)) \
        + struct.pack(">IIII", 0x83125968, more + len(plants) + len(gang_rows), 0, len(stat_rows)) \
        + struct.pack(">IIII", 0xB034FFFD, more + len(plants) + len(gang_rows) + len(stat_rows), 0, len(kept))
    plain = bytearray(b"RSAV" + struct.pack("<IIII", 3, 0xB0, 0, 0))
    plain += bytes(0xB0 - len(plain)) + b"CODE" + bytes(12) + psin + pmap + psch + b"ENDS" + bytes(12)
    plain += bytes(-len(plain) % 16)
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    header = bytearray(0x110)
    struct.pack_into(">I", header, 0, 4)
    encoded = title.encode("utf-16-le")
    header[4:4 + len(encoded)] = encoded
    return bytes(header) + e.update(bytes(plain)) + e.finalize()


def test_rdr2_save_reader(monkeypatch):
    from cairn import saves

    key = bytes(range(128, 160))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    save = make_rdr2_save(key, {"wnt1": 5, "wnt2": 2, "dst1": 1, "mud1": 0})  # 1 skipped, 0 incomplete
    facts = saves.read_facts("rdr2", save)
    assert facts == {saves.rdr2_fact_key("mission:wnt1"), saves.rdr2_fact_key("mission:wnt2")}
    assert saves.rdr2_fact_key("mission:WNT1") == saves.rdr2_fact_key("mission:wnt1")
    assert saves.rdr2_title(save) == "(Autosave) Test (1.0%)"
    assert "2 missions" in saves.describe(facts, "SRDR30000")
    with pytest.raises(saves.SaveError, match="not a Red Dead Redemption 2"):
        saves.read_facts("rdr2", save[:-1])
    with pytest.raises(saves.SaveError, match="not a Red Dead Redemption 2"):
        saves.read_facts("rdr2", make_rdr1_save(key, [1]))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", bytes(32).hex())
    with pytest.raises(saves.SaveError, match="check CAIRN_RDR2_SAVE_KEY"):
        saves.read_facts("rdr2", save)
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", "abc")
    assert not saves.available("rdr2") and "64 hex digits" in saves.problem("rdr2")


def test_rdr2_save_import_ticks_story_missions(tmp_path, monkeypatch):
    key = bytes(range(160, 192))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/rdr2/modes/story"
    assert c.get(base + "/progress").json()["save"]["set_up"]
    # A mission the checklists don't list (rhmrb, "Social Calls With Mr. Macguire") is ignored.
    save = make_rdr2_save(key, {"wnt1": 5, "wnt2": 3, "fin2": 4, "rhmrb": 2})
    c.put(base + "/progress", json={"item": "check:story/american-venom", "done": True})
    c.put(base + "/progress", json={"item": "check:story/american-venom", "done": False})
    r = c.post(base + "/sync/save", content=save, headers={"X-Save-Name": "SRDR30015"})
    assert r.status_code == 200, r.text
    assert r.json()["found"] == 3
    assert sorted(r.json()["added"]) == ["check:story/enter-pursued-by-a-memory", "check:story/outlaws-from-the-west"]
    # The panel can list what the import ticked, after a reload too.
    last = c.get(base + "/progress").json()["save"]["last_import"]
    assert sorted(last["ticked"]) == sorted(r.json()["added"])
    # A save with only unlisted missions says what it found.
    r = c.post(base + "/sync/save", content=make_rdr2_save(key, {"rhmrb": 2}), headers={"X-Save-Name": "SRDR30001"})
    assert r.status_code == 400 and "1 mission done" in r.json()["detail"]


def test_rdr2_mission_save_ids_are_unique_and_known():
    """Every save id in the story checklist comes from the importer's table, once."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("import_rdr2_missions", REPO_PACKS.parent / "tools" / "import_rdr2_missions.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    linked = load_game(REPO_PACKS / "rdr2").modes["story"].save_items()
    strangers = {i for ids in m.STRANGER_IDS.values() for i in ids if i}
    assert {fact.split(":", 1)[1] for fact in linked if fact.startswith("mission:")} == set(m.SAVE_IDS.values()) | strangers
    assert len(set(m.SAVE_IDS.values())) == len(m.SAVE_IDS) == 123
    assert not strangers & set(m.SAVE_IDS.values())


def test_rdr2_save_import_ticks_collectables(tmp_path, monkeypatch):
    """Collectables the save marks found tick their map markers; unfound ones (state 0) don't."""
    key = bytes(range(192, 224))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    save = make_rdr2_save(key, {"wnt1": 5}, items={"consumable_coffee": 3}, collectables={
        "bone_02": 2, "bone_03": 0, "gator_egg_nest_12": 1, "gator_egg_nest_17": 1, "treasure_hunt_loot_09": 1, "rock_04_bgv": 1, "wilderness_chest_12": 1, "orchid_cigar_03": 1,  # chest 12's flag is never set by the game
        "legendary_fish_07": 1, "legendary_fishing_spot_07": 1,  # the fish ticks its pin; the spot record is not used
        0x91377FF2: 1,  # Famous Gunslingers card 8, known only by hash
    }, flags=[0xD4DBE7F5, 0x12345678],  # a grave visited, and an unrelated flag
        discovered=[0xCB45F1D9, 0x12345678],  # a dreamcatcher, and some other place
        # Chest 57's strongbox 2 m from its pin; a camp chest beside chest 13 (not a chest model).
        objects=[("p_strongboxsm_rusted_01x", -614.9, -38.3), ("p_chest03x", 2088.0, 794.0),
                 ("s_footlocker05x", 523.7, 375.0),  # chest 59 is a footlocker
                 # Chests 12 and 22, where the owner's save keeps them: 5.7 m and 25 m from RDOMap's pins.
                 ("s_footlockersnow03x", -1954.1, 1872.8), ("p_strongbox_snow_01x", -948.4, 2170.5)])
    r = c.post("/api/games/rdr2/modes/story/sync/save", content=save)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["added"]) == [
        "check:story/outlaws-from-the-west",
        "check:treasure/poisonous-trail-map-1",
        "marker:alligator_eggs/egg-11",
        "marker:cigarette_cards/famous-gunslingers-outlaws-08",
        "marker:dinosaur_bones/bone-03",
        "marker:dreamcatchers/dreamcatcher-20",
        "marker:graves/grave-06",
        "marker:legendary_fish/perch",
        "marker:orchids/cigar-03",
        "marker:rock_carvings/carving-05",
        "marker:wilderness_chests/chest-12",
        "marker:wilderness_chests/chest-22",
        "marker:wilderness_chests/chest-57",
        "marker:wilderness_chests/chest-59",
    ]


def test_rdr2_collectable_markers_name_their_game_entries():
    from cairn.packs import load_game as load

    mode = load(REPO_PACKS / "rdr2").modes["story"]
    by_cat: dict[str, list] = {}
    for m in mode.markers.values():
        by_cat.setdefault(m.category, []).append(m)
    linked = {cat: sum(1 for m in ms if m.save) for cat, ms in by_cat.items()}
    assert linked["cigarette_cards"] == 143 and linked["dinosaur_bones"] == 30
    assert linked["rock_carvings"] == 10 and linked["wilderness_chests"] == 82 and linked["orchids"] == 130
    assert linked["graves"] == 9
    assert linked["dreamcatchers"] == 20
    # Graves are linked by hash only: the flag names would name the characters (spoilers).
    assert all(m.save.startswith("flag:0x") for m in by_cat["graves"])
    assert mode.save_items()["found:bone_00"].id == "bone-01"
    assert mode.save_items()["found:0x91377ff2"].id == "famous-gunslingers-outlaws-08"
    # The source's duplicate "Gunslingers #12" by Valentine is #1 (confirmed by a player's save).
    gun1 = mode.markers["marker:cigarette_cards/famous-gunslingers-outlaws-01"]
    assert gun1.save == "found:0xd6931dd1" and "Valentine" in gun1.notes
    assert not any("unconfirmed" in m.id for m in by_cat["cigarette_cards"])


def test_rdr2_legendary_fish_link_to_the_number_the_game_gives_them():
    """The game's fishing script pairs each legendary fish (PROVISION_FISH_*_LEGENDARY) with
    LEGENDARY_FISH_NN when the fish enters the player's inventory; each pin's save fact is that
    numbered entry."""
    import importlib.util

    from cairn import saves

    spec = importlib.util.spec_from_file_location(
        "import_rdr2_story_collectibles", REPO_PACKS.parent / "tools" / "import_rdr2_story_collectibles.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    numbers = {
        "catfish-bullhead": 1, "pickeral-chain": 2, "sturgeon-lake": 3, "bass-large-mouth": 4,
        "gar-long-nose": 5, "muskie": 6, "perch": 7, "pickeral-redfin": 8, "bass-rock": 9,
        "bass-small-mouth": 10, "salmon-sockeye": 11, "trout-steelhead": 12, "bluegill": 13,
        "pike-northern": 14,
    }
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    for fish, n in numbers.items():
        want = f"found:legendary_fish_{n:02d}"
        assert mode.markers[f"marker:legendary_fish/{fish}"].save == want
        assert tool.save_link("legendary_fish", fish) == want
        assert saves.rdr2_fact_key(want) == f"found:0x{saves.joaat(f'legendary_fish_{n:02d}'):08x}"
    assert mode.markers["marker:legendary_fish/catfish-channel"].save is None
    assert tool.save_link("legendary_fish", "catfish-channel") is None
    assert tool.LEGENDARY_FISH_NUMBERS == numbers


def test_rdr2_legendary_fish_pins_tick_from_the_compendium():
    """The game enters a caught fish in the compendium, so each legendary fish entry implies its pin,
    the channel catfish (which has no numbered entry) included."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "import_rdr2_compendium", REPO_PACKS.parent / "tools" / "import_rdr2_compendium.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    items = {i.id: i for s in mode.checklists["fish"].sections for i in s.items if i.id.startswith("legendary-")}
    assert {i: item.implies for i, item in items.items()} == {
        i: [f"marker:legendary_fish/{pin}"] for i, pin in tool.LEGENDARY_FISH_MARKERS.items()}
    assert set(tool.LEGENDARY_FISH_MARKERS.values()) == {m.id for m in mode.markers.values() if m.category == "legendary_fish"}
    names = {m.id: m.name for m in mode.markers.values() if m.category == "legendary_fish"}
    assert all(items[i].name.lower() == names[pin].lower() for i, pin in tool.LEGENDARY_FISH_MARKERS.items())


def test_rdr2_objects_near_tool_finds_objects_around_a_pin():
    import importlib.util
    spec = importlib.util.spec_from_file_location("rdr2_objects_near",
                                                  REPO_PACKS.parent / "tools" / "rdr2_objects_near.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from cairn import saves
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    chest = mode.markers["marker:wilderness_chests/chest-15"]
    x, y = mod.pin_world(chest.lat, chest.lng)
    assert chest.save == saves.rdr2_opened_cell(x, y)  # the importer's own link
    box = saves.joaat("p_strongbox_rusted_01x")
    hits = mod.near([(box, x + 3, y + 4, 0.0), (1, x + 30, y, 0.0)], x, y, 25)
    assert [(round(d, 1), m) for d, m, *_ in hits] == [(5.0, box)]
    # Chests 30 and 40 are kept as trunks (the owner's save, December 2026): p_trunk03x and
    # p_trunkvar01x, and they count; other trunk models don't.
    assert saves.joaat("p_trunk03x") == 0x4E303874 and 0x4E303874 in saves.RDR2_STRONGBOXES
    assert saves.joaat("p_trunkvar01x") in saves.RDR2_STRONGBOXES
    assert saves.joaat("p_trunkvar01x_noloot") not in saves.RDR2_STRONGBOXES
    assert saves.joaat("p_trunk01x") not in saves.RDR2_STRONGBOXES
    # An object with no model name (hash 0) counts too: chests 35 and 52 are kept as one (December 2026).
    assert 0 in saves.RDR2_STRONGBOXES
    assert 0xB66B137A in saves.RDR2_STRONGBOXES  # chests 4 and 8 (December 2026)
    for cid, dx in (("chest-04", 2.3), ("chest-08", 3.9)):
        m = mode.markers[f"marker:wilderness_chests/{cid}"]
        mx, my = mod.pin_world(m.lat, m.lng)
        assert m.save in {f"opened:{round((mx + dx) / 5) + a},{round(my / 5) + b}" for a in (-1, 0, 1) for b in (-1, 0, 1)}
    for cid in ("chest-35", "chest-52"):
        m = mode.markers[f"marker:wilderness_chests/{cid}"]
        mx, my = mod.pin_world(m.lat, m.lng)
        assert m.save in {f"opened:{round((mx + 2) / 5) + dx},{round(my / 5) + dy}" for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    c30 = mode.markers["marker:wilderness_chests/chest-30"]
    tx, ty = mod.pin_world(c30.lat, c30.lng)
    assert c30.save == saves.rdr2_opened_cell(tx + 3.3, ty) or c30.save in {
        f"opened:{round((tx + 3.3) / 5) + dx},{round(ty / 5) + dy}" for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def test_rdr2_objects_near_tool_scans_every_pin(tmp_path, monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rdr2_objects_near",
                                                  REPO_PACKS.parent / "tools" / "rdr2_objects_near.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from cairn import saves
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    c30 = mod.pin_world(*(lambda m: (m.lat, m.lng))(mode.markers["marker:wilderness_chests/chest-30"]))
    c13 = mod.pin_world(*(lambda m: (m.lat, m.lng))(mode.markers["marker:wilderness_chests/chest-13"]))
    objects = [(saves.joaat("p_trunk03x"), c30[0] + 3, c30[1], 181.0), (12345, c30[0] + 1, c30[1], 0.0),
               (saves.joaat("p_strongbox_rusted_01x"), c13[0], c13[1] + 2, 0.0)]
    monkeypatch.setattr(saves, "rdr2_key", lambda: b"k" * 32)
    monkeypatch.setattr(saves, "rdr2_objects", lambda data, key: objects)
    save = tmp_path / "SRDR30000"
    save.write_bytes(b"")
    monkeypatch.setattr("sys.argv", ["x", str(save), "wilderness_chests/*"])
    mod.main()
    out = capsys.readouterr().out
    # Only pins with chest-like objects near them, and only those objects (not model 12345).
    assert out.count("Wilderness chest") == 2 and "0x00003039" not in out
    assert "p_trunk03x" in out and "not counted" not in out and out.count("counts as an opened chest") == 2


def test_marker_save_links_reach_edited_marker_files(tmp_path):
    """A marker file the player edited keeps their markers, but save links follow the bundle."""
    seed, live = tmp_path / "seed", tmp_path / "live"
    shutil.copytree(REPO_PACKS / "rdr2", seed / "rdr2")
    seed_packs(live, seed)
    rel = Path("rdr2/story/markers/dreamcatchers.yaml")
    # The player edits a marker's note; the file is now theirs.
    edited = yaml.safe_load((live / rel).read_text())
    edited[0]["notes"] = "my note"
    (live / rel).write_text(yaml.safe_dump(edited))
    # An update links that marker to a save fact.
    bundled = yaml.safe_load((seed / rel).read_text())
    bundled[0]["save"] = "item:dreamcatcher_test"
    (seed / rel).write_text(yaml.safe_dump(bundled))
    report = seed_packs(live, seed)
    after = yaml.safe_load((live / rel).read_text())
    assert after[0]["notes"] == "my note" and after[0]["save"] == "item:dreamcatcher_test"
    assert any("1 save or item links" in u for u in report["updated"])
    # Editing the marker in the app keeps the link.
    store = PackStore(live)
    mode = store.games["rdr2"].modes["story"]
    key = f"marker:dreamcatchers/{after[0]['id']}"
    store.update_marker(mode, key, notes="changed again")
    assert yaml.safe_load((live / rel).read_text())[0]["save"] == "item:dreamcatcher_test"


def test_rdr2_save_import_ticks_stranger_missions(tmp_path, monkeypatch):
    key = bytes(range(224, 256))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    r = c.post("/api/games/rdr2/modes/story/sync/save", content=make_rdr2_save(key, {"rktty1": 3, "rrtl7": 2}))
    assert r.status_code == 200, r.text
    assert sorted(r.json()["added"]) == ["check:strangers/hes-british-of-course-i",
                                         "check:strangers/the-mercies-of-knowledge-vii"]


def test_undead_nightmare_quest_slots_tick_its_missions(tmp_path, monkeypatch):
    """Undead Nightmare strands are quest slots; the story milestones are deeds."""
    key = bytes(range(32))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    save = make_rdr1_save(key, [1, 2], quests=[2, 12, 14, 37])  # Bonnie's strand done (12-14), Sasquatch's last
    r = c.post("/api/games/rdr1/modes/undead-nightmare/sync/save", content=save,
               headers={"X-Save-Name": "RDR2ZOMBIESAVE0.SAV"})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["added"]) == [
        "check:missions/american-imperialism", "check:missions/birth-of-the-conservation-movement",
        "check:missions/love-in-the-time-of-plague", "check:missions/paternal-pride",
    ]


def test_rdr1_strangers_tick_from_quest_slots(tmp_path, monkeypatch):
    """A Stranger ticks once its strand's last quest slot is done, not before."""
    key = bytes(range(32, 64))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    save = make_rdr1_save(key, [1], quests=[43, 44, 45, 46])  # Jenny's strand done; Eva in Peril half done
    r = c.post("/api/games/rdr1/modes/story/sync/save", content=save, headers={"X-Save-Name": "RDR2SAVE0.SAV"})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["added"]) == ["check:story/exodus-in-america", "check:strangers/jennys-faith"]


def test_rdr1_collectable_facts(tmp_path, monkeypatch):
    """Social club bits, outfit scraps and treasure rank; the mode comes from the save itself."""
    import struct

    from cairn import saves

    key = bytes(range(64, 96))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    player = bytearray(416)
    struct.pack_into("<I", player, 260, 16)
    struct.pack_into("<I", player, 268 + 2 * 8, 1 << 17)          # group 2, bit 17
    outfits = bytearray(8 + 31 * 72)
    struct.pack_into("<I", outfits, 0, 31)
    struct.pack_into("<I", outfits, 8 + 2 * 72 + 4, 0b101)       # outfit 2: scraps 0 and 2
    stats = bytearray(8 + 696 * 8)
    struct.pack_into("<f", stats, 8 + 357 * 8, 3.0)              # three treasure hunts
    ambient = bytearray(8 + 4 * 144)
    for i, name in enumerate((b"AM_SS", b"AM_MH", b"AM_SU", b"AM_TH")):
        ambient[8 + i * 144 + 16:8 + i * 144 + 16 + len(name)] = name
    save = make_rdr1_save(key, [1], extra={"gPlayerData": bytes(player), "gOutfits": bytes(outfits),
                                           "gRDR2_Stats": bytes(stats), "gAmbientMissions": bytes(ambient)})
    facts = saves.read_facts("rdr1", save, "anything.sav")
    assert {"bit:2:17", "scrap:2:0", "scrap:2:2", "treasure:1", "treasure:2", "treasure:3"} <= facts
    assert "treasure:4" not in facts and "mission:1" in facts
    # Undead Nightmare challenge names make it a zombie save whatever the file is called.
    for i, name in enumerate((b"AMZSS", b"AMZMH", b"AMZFH", b"AMZTH")):
        ambient[8 + i * 144 + 16:8 + i * 144 + 16 + len(name)] = name
    struct.pack_into("<I", ambient, 8 + 3 * 144 + 8, 10)          # 10: all five Undead treasures
    save = make_rdr1_save(key, [1], extra={"gAmbientMissions": bytes(ambient)})
    facts = saves.read_facts("rdr1", save, "RDR2SAVE0.SAV")
    assert "undead-mission:1" in facts and "undead-treasure:5" in facts and "mission:1" not in facts


def test_rdr1_treasure_hunter_challenges_tick_from_saves(tmp_path, monkeypatch):
    """The treasure count ticks Treasure Hunter ranks; rank 10 comes with the ninth treasure."""
    import struct

    key = bytes(range(96, 128))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    stats = bytearray(8 + 696 * 8)
    ambient = bytearray(8 + 4 * 144)
    for i, name in enumerate((b"AM_SS", b"AM_MH", b"AM_SU", b"AM_TH")):
        ambient[8 + i * 144 + 16:8 + i * 144 + 16 + len(name)] = name
    base = "/api/games/rdr1/modes/story"
    for found, rank10 in ((3.0, False), (9.0, True)):
        struct.pack_into("<f", stats, 8 + 357 * 8, found)
        save = make_rdr1_save(key, [1], extra={"gRDR2_Stats": bytes(stats), "gAmbientMissions": bytes(ambient)})
        assert c.post(base + "/sync/save", content=save).status_code == 200
        done = set(c.get(base + "/progress").json()["done"])
        assert {f"check:challenges/treasure-hunter-{n}" for n in range(1, int(found) + 1)} <= done
        assert f"check:challenges/treasure-hunter-{int(found) + 1}" not in done or found == 9.0
        assert ("check:challenges/treasure-hunter-10" in done) is rank10
    # Undead Nightmare: its own five treasures.
    for i, name in enumerate((b"AMZSS", b"AMZMH", b"AMZFH", b"AMZTH")):
        ambient[8 + i * 144 + 16:8 + i * 144 + 16 + len(name)] = name
    struct.pack_into("<I", ambient, 8 + 3 * 144 + 8, 2)
    save = make_rdr1_save(key, [1], extra={"gAmbientMissions": bytes(ambient)})
    r = c.post("/api/games/rdr1/modes/undead-nightmare/sync/save", content=save)
    assert r.status_code == 200, r.text
    assert {"check:challenges/undead-treasure-hunter-1", "check:challenges/undead-treasure-hunter-2"} <= set(r.json()["added"])
    assert "check:challenges/undead-treasure-hunter-3" not in r.json()["added"]


def test_checklist_can_own_a_marker_category(tmp_path):
    """RDR2 treasure: one counted checklist; its pins share item ids and are not counted twice."""
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    treasure = mode.checklists["treasure"]
    assert treasure.markers == "treasure" and treasure.group == "Collectibles"
    assert not mode.categories["treasure"].tracked
    items = {i.id for i in treasure.items()}
    pins = {m.id for m in mode.markers.values() if m.category == "treasure"}
    assert pins <= items  # every pin is a step
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    pack = c.get("/api/games/rdr2/modes/story").json()
    assert next(l for l in pack["checklists"] if l["id"] == "treasure")["markers"] == "treasure"
    # Ticking the step is what the pin shows; the total counts it once.
    before = c.get("/api/games/rdr2/modes/story/progress").json()["summary"]["total"]
    c.put("/api/games/rdr2/modes/story/progress", json={"item": "check:treasure/jack-hall-gang-map-2", "done": True})
    after = c.get("/api/games/rdr2/modes/story/progress").json()["summary"]
    assert after["total"] == before and after["checklists"]["treasure"]["done"] == 1


def test_several_pins_can_be_one_entry(tmp_path):
    """item: makes a pin an entry of the checklist owning its category: copies of one book."""
    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "rdr2", packs / "rdr2")
    rel = packs / "rdr2" / "story" / "markers" / "treasure.yaml"
    pins = yaml.safe_load(rel.read_text())
    copy = {**{k: v for k, v in pins[0].items() if k != "save"}, "id": "a-second-copy", "item": pins[0]["id"],
            "pos": pins[1]["pos"]}
    rel.write_text(yaml.safe_dump([*pins, copy]))
    mode = load_game(packs / "rdr2").modes["story"]
    assert mode.markers["marker:treasure/a-second-copy"].item == pins[0]["id"]
    c = TestClient(create_app(packs, tmp_path / "db.sqlite"))
    pack = c.get("/api/games/rdr2/modes/story").json()
    assert next(m for m in pack["markers"] if m["id"] == "a-second-copy")["item"] == pins[0]["id"]
    # It must name an entry of the owning checklist, and only an owned category can have it.
    rel.write_text(yaml.safe_dump([*pins, {**copy, "item": "no-such-step"}]))
    with pytest.raises(PackError, match="item 'no-such-step' is not an entry of checklist 'treasure'"):
        load_game(packs / "rdr2")
    rel.write_text(yaml.safe_dump(pins))
    dc = packs / "rdr2" / "story" / "markers" / "dreamcatchers.yaml"
    catchers = yaml.safe_load(dc.read_text())
    catchers[0]["item"] = "anything"
    dc.write_text(yaml.safe_dump(catchers))
    with pytest.raises(PackError, match="has item: but no checklist owns the category"):
        load_game(packs / "rdr2")


def test_marker_item_links_reach_edited_marker_files(tmp_path):
    """Like save: links, item: links on bundled markers follow the bundle into an edited file."""
    seed, live = tmp_path / "seed", tmp_path / "live"
    shutil.copytree(REPO_PACKS / "rdr2", seed / "rdr2")
    rel = Path("rdr2/story/markers/treasure.yaml")
    bundled = yaml.safe_load((seed / rel).read_text())
    bundled.append({**{k: v for k, v in bundled[0].items() if k != "save"}, "id": "a-second-copy",
                    "pos": bundled[1]["pos"]})
    (seed / rel).write_text(yaml.safe_dump(bundled))
    seed_packs(live, seed)
    edited = yaml.safe_load((live / rel).read_text())
    edited[0]["notes"] = "my note"
    (live / rel).write_text(yaml.safe_dump(edited))
    bundled[-1]["item"] = bundled[0]["id"]
    (seed / rel).write_text(yaml.safe_dump(bundled))
    report = seed_packs(live, seed)
    after = {m["id"]: m for m in yaml.safe_load((live / rel).read_text())}
    assert after[bundled[0]["id"]]["notes"] == "my note" and after["a-second-copy"]["item"] == bundled[0]["id"]
    assert any("1 save or item links" in u for u in report["updated"])


def test_owned_marker_category_must_not_be_counted(tmp_path):
    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "rdr2", packs / "rdr2")
    mode_file = packs / "rdr2" / "story" / "mode.yaml"
    mode_file.write_text(mode_file.read_text().replace(
        "  - id: treasure\n    name: Treasure hunts\n    icon: map\n    group: Collectibles\n    colour: \"#f2d024\"\n    tracked: false",
        "  - id: treasure\n    name: Treasure hunts\n    icon: map\n    group: Collectibles\n    colour: \"#f2d024\"\n    tracked: true"))
    with pytest.raises(PackError, match="must have tracked: false"):
        load_game(packs / "rdr2")


def make_stardew_save(fish=(), cooked=(), crafted=(), museum=(), bundles=None, shipped=None) -> bytes:
    """A cut-down Stardew Valley save: the parts cairn/saves.py reads, laid out as the game writes them.
    bundles: {"Room/index": ("Name/reward/id count quality .../...", [true/false per ingredient])}."""
    xsi = 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'

    def entries(pairs, key_type="string", value=lambda v: f"<int>{v}</int>"):
        return "".join(f"<item><key><{key_type}>{k}</{key_type}></key><value>{value(v)}</value></item>" for k, v in pairs)

    bundles = bundles or {}
    data = "".join(f"<item><key><string>{k}</string></key><value><string>{v[0]}</string></value></item>"
                   for k, v in bundles.items())
    flags = "".join(
        f"<item><key><int>{k.split('/')[1]}</int></key><value><ArrayOfBoolean>"
        + "".join(f"<boolean>{'true' if f else 'false'}</boolean>" for f in v[1])
        + "</ArrayOfBoolean></value></item>"
        for k, v in bundles.items())
    return (
        f'<?xml version="1.0" encoding="utf-8"?><SaveGame {xsi}><player><name>Test</name>'
        f'<fishCaught>{entries([(f, "<ArrayOfInt><int>1</int></ArrayOfInt>") for f in fish], value=lambda v: v)}</fishCaught>'
        f"<recipesCooked>{entries([(c, 1) for c in cooked])}</recipesCooked>"
        f"<basicShipped>{entries(list((shipped or {}).items()))}</basicShipped>"
        f"<craftingRecipes>{entries(list(crafted.items()) if isinstance(crafted, dict) else [])}</craftingRecipes>"
        "</player><locations>"
        f'<GameLocation xsi:type="LibraryMuseum"><museumPieces>'
        + "".join(f"<item><key><Vector2><X>{i}</X><Y>9</Y></Vector2></key><value><string>{m}</string></value></item>"
                  for i, m in enumerate(museum))
        + "</museumPieces></GameLocation>"
        f'<GameLocation xsi:type="CommunityCenter"><bundles>{flags}</bundles></GameLocation>'
        f"</locations><bundleData>{data}</bundleData></SaveGame>"
    ).encode()


def test_stardew_save_reader():
    from cairn import saves

    save = make_stardew_save(
        fish=["(O)128", "131"], cooked=["194"], crafted={"Cherry Bomb": 2, "Wood Fence": 0, "Spring Seeds": 1},
        shipped={"(O)16": 3, "180": 1, "24": 0},
        museum=["(O)96"],
        bundles={"Crafts Room/13": ("Construction/O 495 30/388 99 0 388 99 0 390 99 0 709 10 0/14",
                                    [False, True, True, False]),
                 "Vault/23": ("2,500g/O 220 3/-1 2500 2500/4/5", [True])})
    facts = saves.stardew_facts(save, b"")
    assert facts == {"fish:128", "fish:131", "cooked:194", "crafted:cherrybomb", "crafted:springseeds",
                     "shipped:16", "shipped:180",
                     "museum:96", "bundle:construction:388#2", "bundle:construction:390", "bundle:g2500:-1"}
    assert "kinds of fish caught: 2" in saves.describe(facts, "Test_1")
    with pytest.raises(saves.SaveError, match="SaveGameInfo"):
        saves.stardew_facts(b'<?xml version="1.0"?><Farmer><name>Test</name></Farmer>', b"")
    with pytest.raises(saves.SaveError, match="entities"):
        saves.stardew_facts(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><SaveGame/>', b"")
    with pytest.raises(saves.SaveError):
        saves.stardew_facts(b"<SaveGame><player>", b"")


def test_stardew_save_import_ticks_checklists(tmp_path):
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    assert "stardew" in c.get("/api/config").json()["saves"]
    base = "/api/games/stardew/modes/main"
    save = make_stardew_save(
        # Keys as a 1.6.15 save writes them: "Wild Seeds (Sp)", and text ids for 1.6 objects ("Moss").
        fish=["(O)128"], cooked=["194"], crafted={"Cherry Bomb": 1, "Grass Starter": 0, "Wild Seeds (Sp)": 2,
                                                  "Transmute (Fe)": 1}, shipped={"(O)16": 2, "180": 1, "Moss": 3},
        museum=["126"],
        bundles={"Pantry/3": ("Quality Crops/BO 15 1/24 5 2 254 5 2 276 5 2 270 5 2/6/3", [True, False, False, False]),
                 "Crafts Room/13": ("Construction/O 495 30/388 99 0 388 99 0 390 99 0 709 10 0/14",
                                    [False, True, False, False])})
    r = c.post(base + "/sync/save?name=Test_1", content=save)
    assert r.status_code == 200, r.text
    added = set(r.json()["added"])
    assert {"check:fish/pufferfish", "check:cooking/fried-egg", "check:crafting/cherry-bomb",
            "check:museum/strange-doll-green", "check:crafting/wild-seeds-sp", "check:crafting/transmute-fe",
            "check:shipping/wild-horseradish", "check:shipping/egg-brown", "check:shipping/moss"} <= added
    assert "check:shipping/egg-white" not in added
    assert "check:crafting/grass-starter" not in added  # learned, never crafted
    assert "check:bundles/quality-crops-bundle-parsnip" in added  # gold Parsnip, the first slot
    construction = {k for k in added if "construction" in k}
    assert construction == {"check:bundles/construction-bundle-wood-2"}
    # Saves are big XML files: more than the 2 MB other formats allow is fine.
    big = save.replace(b"<name>Test</name>", b"<name>Test</name>" + b"<x/>" * 800_000)
    assert len(big) > 2 * 1024 * 1024
    assert c.post(base + "/sync/save", content=big).status_code == 200


def make_skyrim_save(changes, plugins=("Skyrim.esm", "Update.esm", "Dawnguard.esm", "HearthFires.esm",
                                       "Dragonborn.esm"), forms=(), compress=True, light=(), scripts=()):
    """A Skyrim SE save laid out as UESP documents it, holding only what the reader needs:
    changes are (refID int, change flags, type, data bytes); scripts are names for the script data."""
    import struct
    import lz4.block

    def w(text):
        b = text.encode()
        return struct.pack("<H", len(b)) + b

    width, height = 2, 1
    header = (struct.pack("<II", 12, 7) + w("Dovahkiin") + struct.pack("<I", 20) + w("Whiterun") + w("4E 201")
              + w("NordRace") + struct.pack("<H", 0) + struct.pack("<ff", 0, 1) + bytes(8)
              + struct.pack("<II", width, height) + struct.pack("<H", 2 if compress else 0))
    info = bytes([len(plugins)]) + b"".join(w(p) for p in plugins)
    info += struct.pack("<H", len(light)) + b"".join(w(p) for p in light)
    table1 = b"".join(struct.pack("<II", t, 0) for t in range(9))
    table2 = b"".join(struct.pack("<II", t, 0) for t in range(100, 115))
    cf = b""
    for ref, flags, kind, data in changes:
        cf += ref.to_bytes(3, "big") + struct.pack("<I", flags) + bytes([kind, 74, len(data), 0]) + data
    papyrus = struct.pack("<H", 4) + struct.pack("<H", len(scripts)) + b"".join(w(n) for n in scripts)
    table3 = b"".join(struct.pack("<II", t, len(papyrus) if t == 1001 else 0) + (papyrus if t == 1001 else b"")
                      for t in range(1000, 1005))
    form_ids = struct.pack("<I", len(forms)) + b"".join(struct.pack("<I", f) for f in forms)
    tail = struct.pack("<I", 0) + struct.pack("<I", 4) + struct.pack("<I", 0)
    before = 1 + 4 + len(info) + 100  # form version, info size, info, location table
    base = 1234  # offsets count from the start of the file in real saves, not from the body
    t1 = base + before
    t2, at_cf = t1 + len(table1), t1 + len(table1) + len(table2)
    t3 = at_cf + len(cf)
    at_ids = t3 + len(table3)
    table = struct.pack("<10I", at_ids, at_ids + len(form_ids) + 4, t1, t2, at_cf, t3, 9, 15, 5, len(changes)) + bytes(60)
    body = bytes([78]) + struct.pack("<I", len(info)) + info + table + table1 + table2 + cf + table3 + form_ids + tail
    packed = lz4.block.compress(body, store_size=False) if compress else body
    return (b"TESV_SAVEGAME" + struct.pack("<I", len(header)) + header + bytes(4 * width * height)
            + struct.pack("<II", len(body), len(packed)) + packed)


def test_skyrim_save_reader():
    from cairn import saves

    player = bytes(5) + b"junk" + (0x40_0000 | 0x61CC9).to_bytes(3, "big") + (1).to_bytes(4, "little", signed=True) + b"\x00"
    # Dragonborn's Ahzidal (04 0240FE) is held through the form id table (index 2), and a mod's form
    # through index 3; Krosis (00 061CB9) was taken from its container (a negative count).
    container = (2).to_bytes(3, "big") + (1).to_bytes(4, "little") + b"\x00"
    chest = (0x40_0000 | 0x61CB9).to_bytes(3, "big") + (-1).to_bytes(4, "little", signed=True) + b"\x00"
    changes = [
        (0x40_0000 | 0x1AFEA, 0x40, 13, b""),                 # a book read: 2920, Frostfall
        (0x40_0000 | 0x1AFF8, 0x20, 13, b""),                 # a skill book that taught its skill
        (0x40_0000 | 0x1B007, 0x04, 13, b""),                 # a book changed some other way
        (0x40_0000 | 0x7F956, 0x08, 0, bytes(34)),             # a stone moved off its spot (cell changed)
        (0x40_0000 | 0x7F95D, 0x02, 0, bytes(27)),             # a stone only nudged
        (0x40_0000 | 0x14, 0x20, 1, player),                   # the player, carrying Vokun
        (0x40_0000 | 0x12345, 0x20, 0, container),             # a chest holding Ahzidal
        (0x40_0000 | 0x23456, 0x20, 0, chest),
        (3, 0x40, 13, b""),                                    # a mod's book
    ]
    forms = [0x05000001, 0x040240FE, 0x05000002]  # Dragonborn is the 5th plugin (slot 4); 05 a mod
    plugins = ("Skyrim.esm", "Update.esm", "Dawnguard.esm", "HearthFires.esm", "Dragonborn.esm", "Mod.esp")
    for compress in (True, False):
        facts = saves.read_facts("skyrim", make_skyrim_save(changes, plugins, forms, compress), "Save 7.ess")
        assert set(facts) == {"read:0001AFEA", "read:0001AFF8", "taken:0007F956"}
        assert "has:00061CC9" in facts and "has:040240FE" in facts
        assert "has:00061CB9" not in facts  # taken from a container, not held anywhere
        assert "has:0001AFEA" not in facts
        assert "has:04039D2B|00061CC9" in facts and "read:0001B007|0001AFEA" in facts
        # An alternative may be another kind of fact: a book that vanishes once read.
        assert "has:0001AFEA|read:0001AFEA" in facts and "has:04039D2B|taken:0007F956" in facts
        assert "has:0001AFEA|read:0001B007" not in facts
    assert saves.skyrim_fact_key("has:04039d2b|00061cc9") == "has:04039D2B|00061CC9"
    assert saves.skyrim_fact_key("has:0001a332|read:0001a332|0001b007") == "has:0001A332|read:0001A332|0001B007"
    assert saves.skyrim_fact_key("has:0003a070|quest:tg08b:200") == "has:0003A070|quest:TG08B:200"
    assert "2 books read" in saves.describe(facts, "Save 7.ess")
    with pytest.raises(saves.SaveError, match="not a Skyrim save"):
        saves.read_facts("skyrim", b"RSAV" + bytes(100))
    good = make_skyrim_save(changes, plugins, forms)
    with pytest.raises(saves.SaveError, match="damaged"):
        saves.read_facts("skyrim", good[:-40])
    assert saves.available("skyrim") and saves.max_bytes("skyrim") > 2 * 1024 * 1024


def skyrim_quest_form(stages, flags=0x80000001):
    """A QUST change form's data: form flags (when set), then the stages as (stage, done)."""
    import struct
    out = bytes(6) if flags & 1 else b""
    n = len(stages)
    out += bytes([n << 2]) if n < 64 else struct.pack("<H", (n << 2) | 1)
    return out + b"".join(struct.pack("<hB", st, done) for st, done in stages)


def test_skyrim_save_reads_quest_stages():
    from cairn import saves

    changes = [
        (0x40_0000 | 0x1ED86, 0x80000001, 8, skyrim_quest_form([(10, 1), (20, 1), (30, 0)])),  # MQ101
        (2, 0x80000000, 8, skyrim_quest_form([(100, 1)], 0x80000000)),  # Dragonborn's, via the form id table
        (0x40_0000 | 0x22222, 0x80000000, 8, skyrim_quest_form([(5, 1)], 0x80000000)),  # no script names it
        (0x40_0000 | 0x33333, 0x80000000, 8, b"\x08"),      # damaged: says 2 stages, holds none
    ]
    save = make_skyrim_save(changes, forms=[0x0001ED86, 0x04017F01], scripts=[
        "QF_MQ101_0001ED86", "QF_DLC2MQ01_02017F01", "mq101questscript", "QF_SomeModQuest_05000001"])
    facts = saves.read_facts("skyrim", save)
    assert {f for f in facts if f.startswith("quest:")} == {"quest:MQ101:10", "quest:MQ101:20", "quest:DLC2MQ01:100"}
    assert saves.skyrim_fact_key("quest:mq101:30|MQ101:20") in facts
    assert "quest:MQ101:30" not in facts
    assert "quest stages done" in saves.describe(facts, "x.ess")


def test_skyrim_save_import_ticks_checklists(tmp_path):
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/skyrim/modes/main"
    player = (0x40_0000 | 0x61CC9).to_bytes(3, "big") + (1).to_bytes(4, "little") + b"\x00"     # Vokun
    miraak = (1).to_bytes(3, "big") + (1).to_bytes(4, "little") + b"\x00"                          # via the table
    save = make_skyrim_save([
        (0x40_0000 | 0x1AFEA, 0x40, 13, b""),        # 2920, Frostfall, v10 (Conjuration)
        (0x40_0000 | 0x1B27A, 0x60, 13, b""),        # Vernaccus and Bourlor's second copy
        (0x40_0000 | 0x7F956, 0x08, 0, bytes(34)),    # the stone in Whiterun's Hall of the Dead
        (0x40_0000 | 0x14, 0x20, 1, player),
        (0x40_0000 | 0x5555, 0x20, 0, miraak),
        (0x40_0000 | 0x1ED86, 0x80000001, 8, skyrim_quest_form([(150, 1), (900, 1)])),  # Unbound
    ], forms=[0x04039FA2], scripts=["QF_MQ101_0001ED86"])
    r = c.post(base + "/sync/save?name=Save 3.ess", content=save)
    assert r.status_code == 200, r.text
    assert set(r.json()["added"]) == {
        "check:skill-books/2920-frostfall-v10", "check:skill-books/vernaccus-and-bourlor",
        "check:stones-of-barenziah/hall-of-the-dead", "check:dragon-priest-masks/vokun",
        "check:dragon-priest-masks/miraak", "check:quests-main-quest/unbound"}
    # A save from another game is refused in words.
    r = c.post(base + "/sync/save?name=x.ess", content=b"RSAV" + bytes(64))
    assert r.status_code == 400 and "not a Skyrim save" in r.text


def test_history_lists_done_entries_newest_first(tmp_path):
    db = tmp_path / "db.sqlite"
    c = TestClient(create_app(REPO_PACKS, db))
    base = "/api/games/stardew/modes/main"
    assert c.get(base + "/history").json() == {"total": 0, "entries": []}
    first, second, gone = "check:fish/pufferfish", "check:fish/anchovy", "check:fish/tuna"
    for item in (first, second, gone):
        assert c.put(base + "/progress", json={"item": item, "done": True}).status_code == 200
    c.put(base + "/progress", json={"item": gone, "done": False})
    # Times are stored to the second: date the first one back so the order is certain.
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE done SET done_at = '2026-01-01T10:00:00Z' WHERE item = ?", (first,))
        conn.execute("INSERT INTO done (profile, game, mode, item, source) VALUES "
                     "('default', 'stardew', 'main', 'check:fish/not-in-the-pack', 'save')")
    body = c.get(base + "/history").json()
    assert body["total"] == 2
    assert [e["item"] for e in body["entries"]] == [second, first]
    assert body["entries"][1] == {"item": first, "at": "2026-01-01T10:00:00Z", "source": "user"}
    assert len(c.get(base + "/history?limit=1").json()["entries"]) == 1


def test_backup_round_trip_and_restore_only_adds(tmp_path):
    src = TestClient(create_app(REPO_PACKS, tmp_path / "a.sqlite"))
    stardew, rdr2 = "/api/games/stardew/modes/main", "/api/games/rdr2/modes/story"
    src.put(stardew + "/progress", json={"item": "check:fish/pufferfish", "done": True})
    src.put(stardew + "/progress", json={"item": "check:fish/tuna", "done": True})
    src.put(stardew + "/progress", json={"item": "check:fish/tuna", "done": False})  # unticked
    src.put(rdr2 + "/progress", json={"item": "check:story/outlaws-from-the-west", "done": True})
    src.put(rdr2 + "/settings", json={"reveal": "ch2"})
    src.put(stardew + "/notes", json={"item": "check:fish/pufferfish", "text": "Ocean, sunny summer afternoons"})
    r = src.get("/api/backup")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    backup = r.json()
    assert backup["cairn_backup"] == 1
    assert {(d["game"], d["item"]) for d in backup["done"]} == {
        ("stardew", "check:fish/pufferfish"), ("rdr2", "check:story/outlaws-from-the-west")}
    assert backup["dismissed"] == [{"game": "stardew", "mode": "main", "item": "check:fish/tuna"}]
    # Another server, where the player has already done other things (and tuna).
    dst = TestClient(create_app(REPO_PACKS, tmp_path / "b.sqlite"))
    dst.put(stardew + "/progress", json={"item": "check:fish/anchovy", "done": True})
    dst.put(stardew + "/progress", json={"item": "check:fish/tuna", "done": True})
    r = dst.post("/api/backup", content=json.dumps(backup))
    assert r.status_code == 200, r.text
    assert r.json()["added"] == {"done": 2, "dismissed": 0, "settings": 1, "notes": 1}
    done = set(dst.get(stardew + "/progress").json()["done"])
    assert done == {"check:fish/pufferfish", "check:fish/anchovy", "check:fish/tuna"}  # nothing removed
    assert dst.get(stardew + "/progress").json()["notes"] == {"check:fish/pufferfish": "Ocean, sunny summer afternoons"}
    history = dst.get(stardew + "/history").json()["entries"]
    kept = next(e for e in history if e["item"] == "check:fish/pufferfish")
    assert kept["at"] == next(d["done_at"] for d in backup["done"] if d["item"] == "check:fish/pufferfish")
    assert "check:story/outlaws-from-the-west" in dst.get(rdr2 + "/progress").json()["done"]
    assert dst.get(rdr2 + "/progress").json()["reveal"] == "ch2"
    # Again: nothing new.
    assert dst.post("/api/backup", content=json.dumps(backup)).json()["added"]["done"] == 0
    # Not a backup.
    for bad in (b"nope", b"{}", json.dumps({"cairn_backup": 1, "done": [{"game": "x"}]}).encode(),
                json.dumps({"cairn_backup": 1, "done": [{"game": "x", "mode": "y", "item": "z",
                                                         "done_at": "yesterday", "source": "user"}]}).encode()):
        assert dst.post("/api/backup", content=bad).status_code == 400


def test_mode_exports_as_csv(tmp_path):
    import csv
    import io

    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/rdr2/modes/story"
    c.put(base + "/progress", json={"item": "check:story/outlaws-from-the-west", "done": True})
    r = c.get(base + "/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    by_key = {row["key"]: row for row in rows}
    first = by_key["check:story/outlaws-from-the-west"]
    assert first["done"] == "yes" and first["ticked_by"] == "you" and first["name"] == "Outlaws from the West"
    assert any(row["type"] == "marker" for row in rows)
    # Later chapters stay hidden until revealed.
    assert any(row["name"] == "Hidden entry" and row["done"] == "no" for row in rows)



def test_rdr2_save_import_ticks_the_compendium(tmp_path, monkeypatch):
    from cairn import saves

    key = bytes(range(64, 96))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    by_name = {i.name: i for c in mode.checklists.values() if c.group == "Compendium" for i in c.items()}
    ginseng, oregano, blackberry = by_name["Alaskan Ginseng"], by_name["Oregano"], by_name["Blackberry"]
    raiders, laramie = by_name["Lemoyne Raiders"], by_name["The Laramie Gang"]
    h = lambda item: int(item.save.split(":")[1], 16)  # noqa: E731
    # Blackberry's flag is 0, but a stat about it counts it, as in the game's own menu.
    save = make_rdr2_save(key, {}, compendium={h(ginseng): 1, h(oregano): 0, h(blackberry): 0},
                          gangs={h(raiders): 151, h(laramie): 0}, stats=[h(blackberry)])
    facts = saves.rdr2_facts(save, key)
    assert {f for f in facts if f.startswith("compendium:")} == {ginseng.save, raiders.save, blackberry.save}
    assert "3 compendium entries" in saves.describe(facts, "SRDR30000")
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    r = c.post("/api/games/rdr2/modes/story/sync/save?name=SRDR30000", content=save)
    assert r.status_code == 200, r.text
    assert set(r.json()["added"]) == {ginseng.key, raiders.key, blackberry.key}


def test_rdr2_compendium_checklist_is_complete_and_unique():
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    lists = {c.id: c for c in mode.checklists.values() if c.group == "Compendium"}
    sizes = {i: len(c.items()) for i, c in lists.items()}
    # Every entry the save lists, less one weapon and one piece of equipment with no name in the game's text.
    assert sizes == {"animals": 178, "fish": 30, "horses": 19, "plants": 43, "weapons": 63, "equipment": 78, "gangs": 6}
    items = [i for c in lists.values() for i in c.items()]
    links = [i.save for i in items]
    assert len(set(links)) == len(links) and all(re.fullmatch(r"compendium:0x[0-9a-f]{8}", x) for x in links)
    by_name = {i.name: i for i in items}
    assert by_name["Micah's Revolver"].spoiler == "ep2"  # the ending stays hidden
    # They were one "compendium" checklist; progress saved under it moves to these.
    assert all(c.previous_ids == ["compendium"] for c in lists.values())


def test_steam_ticks_carry_the_unlock_time(steam_app):
    c, fake = steam_app
    c.put("/api/profile", json={"steam_id": STEAM_ID})
    # The player ticked the implied entry by hand today; Steam knows it happened in 2023.
    c.put(BASE + "/progress", json={"item": "check:story/move-in", "done": True})
    c.post(BASE + "/sync/steam")
    when = {e["item"]: e["at"] for e in c.get(BASE + "/history").json()["entries"]}
    assert when["check:achievements/first"] == "2023-11-14T22:13:20Z"  # unlocktime 1700000000
    assert when["check:story/move-in"] == "2023-11-14T22:13:20Z"  # moved back, still the player's tick
    assert c.get(BASE + "/progress").json()["sources"] == {"check:achievements/first": "steam"}
    # A later unlock time never moves a date forward.
    fake.unlocked = {"ACH_1": 1800000000}
    c.post(BASE + "/sync/steam")
    assert {e["item"]: e["at"] for e in c.get(BASE + "/history").json()["entries"]}["check:story/move-in"] \
        == "2023-11-14T22:13:20Z"


def test_rdr2_save_ticks_are_dated_by_the_save(tmp_path, monkeypatch):
    from cairn import saves

    key = bytes(range(32, 64))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    save = make_rdr2_save(key, {"wnt1": 2}, title="(Autosave) Outlaws from the West (1.0%) - 07/17/21 22:47:38")
    assert saves.rdr2_saved_at(save).isoformat() == "2021-07-17T22:47:38"
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/rdr2/modes/story"
    # getTimezoneOffset() is -60 an hour ahead of UTC (UTC+1), so 22:47 local is 21:47 UTC.
    r = c.post(base + "/sync/save?name=SRDR30000&tz=-60", content=save)
    assert r.status_code == 200, r.text
    entry = c.get(base + "/history").json()["entries"][0]
    assert entry == {"item": "check:story/outlaws-from-the-west", "at": "2021-07-17T21:47:38Z", "source": "save"}
    # A title without a date gives no date (the import then uses now).
    assert saves.rdr2_saved_at(make_rdr2_save(key, {}, title="Test")) is None



def test_notes_are_per_profile_kept_on_reset_and_exported(tmp_path):
    import csv
    import io

    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    base = "/api/games/rdr2/modes/story"
    item = "check:story/outlaws-from-the-west"
    assert c.put(base + "/notes", json={"item": item, "text": "  Came back at night  "}).json()["text"] == "Came back at night"
    landmark = next(m["key"] for m in c.get(base).json()["markers"] if m["category"] == "settlements")
    assert c.put(base + "/notes", json={"item": landmark, "text": "Good camp"}).status_code == 200  # landmarks too
    assert c.put(base + "/notes", json={"item": "check:story/nope", "text": "x"}).status_code == 400
    assert c.put(base + "/notes", json={"item": item, "text": "x" * 2001}).status_code == 422
    assert c.get(base + "/progress").json()["notes"] == {item: "Came back at night", landmark: "Good camp"}
    assert c.get(base + "/progress?profile=other").json()["notes"] == {}
    c.delete(base + "/progress")  # reset clears progress, not notes
    assert c.get(base + "/progress").json()["notes"][item] == "Came back at night"
    rows = {r["key"]: r for r in csv.DictReader(io.StringIO(c.get(base + "/export.csv").text))}
    assert rows[item]["my_note"] == "Came back at night"
    c.put(base + "/notes", json={"item": item, "text": ""})  # empty deletes
    assert item not in c.get(base + "/progress").json()["notes"]


def test_installable_as_an_app(tmp_path):
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    manifest = c.get("/site.webmanifest").json()
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
    for icon in manifest["icons"]:
        assert c.get("/" + icon["src"]).status_code == 200, icon["src"]
    assert {i.get("purpose") for i in manifest["icons"]} >= {"any", "maskable"}
    sw = c.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["cache-control"] == "no-cache"
    assert '"/api/"' in sw.text  # progress is never served from the cache


def test_map_styles_from_the_pack_and_the_local_file(tmp_path, caplog):
    import shutil
    import zipfile

    import importlib.util

    spec = importlib.util.spec_from_file_location("add_rdomap_styles", Path(__file__).parent.parent / "tools" / "add_rdomap_styles.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "rdr2", packs / "rdr2")
    # A synthetic archive in RDOMap's layout, with a "detailed" style that must never be copied.
    archive = tmp_path / "tiles.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for style in ("darkmode", "black", "detailed"):
            z.writestr(f"webp/{style}/3/2_2.webp", b"RIFF....WEBP")
    detailed = packs / "rdr2" / "assets" / "rdomap" / "detailed"
    # Only with --detailed (the owner's own choice), and a re-run without it takes them away.
    assert tool.extract(archive, packs / "rdr2", detailed=True) == {"darkmode": 1, "black": 1, "detailed": 1}
    assert detailed.is_dir() and "rdr2map.com" in tool.styles_yaml(detailed=True)
    counts = tool.extract(archive, packs / "rdr2")
    assert counts == {"darkmode": 1, "black": 1}
    assert not detailed.exists() and "detailed" not in tool.styles_yaml()
    (packs / "rdr2" / "map-styles.yaml").write_text(tool.styles_yaml() + "nowhere:\n  - {id: x, tiles: {url: a.png}}\n")
    c = TestClient(create_app(packs, tmp_path / "db.sqlite"))
    world = c.get("/api/games/rdr2/modes/story").json()["maps"][0]
    assert [(s["id"], s["background"]) for s in world["styles"]] == [("dark", "#3d3d3d"), ("black", "#000000")]
    assert world["styles"][0]["url"] == "/api/games/rdr2/assets/rdomap/darkmode/{z}/{x}_{y}.webp"
    tile = c.get("/api/games/rdr2/assets/rdomap/black/3/2_2.webp")
    assert tile.status_code == 200
    # Tiles are cached by the browser (a map view loads hundreds); progress never is.
    assert tile.headers["cache-control"].startswith("private, max-age=")
    assert c.get("/api/games/rdr2/assets/rdomap/black/3/9_9.webp").headers["cache-control"] == "no-store"
    assert c.get("/api/games/rdr2/modes/story/progress").headers["cache-control"] == "no-store"
    assert "'nowhere' is not a map" in caplog.text  # a bad local entry is skipped, not fatal
    # Packs can ship styles too; bad ones are pack errors.
    game = yaml.safe_load((packs / "rdr2" / "game.yaml").read_text())
    game["maps"][0]["styles"] = [{"id": "sepia", "tiles": {"url": "https://example.com/{z}/{x}/{y}.png"}},
                                 {"id": "Bad Id", "tiles": {"url": "x"}}]
    (packs / "rdr2" / "game.yaml").write_text(yaml.safe_dump(game))
    with pytest.raises(PackError, match="style needs an id"):
        load_game(packs / "rdr2")


def test_gtadb_map_tiles_style_the_gta6_image_map(tmp_path):
    """tools/add_gtadb_map.py: the tile pyramid's layout, and the style it adds to Leonida."""
    import importlib.util
    import shutil

    spec = importlib.util.spec_from_file_location("add_gtadb_map", Path(__file__).parent.parent / "tools" / "add_gtadb_map.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    # Zoom 0 is the overview image's own pixels; each zoom doubles them.
    assert tool.tile_counts(0) == (10, 13) and tool.tile_counts(tool.MAX_ZOOM) == (80, 104)
    assert tool.units_per_pixel(3) == pytest.approx(1.7)
    # The overview image covers the wiki map exactly, 13.6 units to a pixel.
    assert tool.MAP_UNITS == (tool.IMAGE_SIZE[0] * 13.6, pytest.approx(tool.IMAGE_SIZE[1] * 13.6, abs=13.6))
    assert tool.source_name("GTA6_map_z6_16_21.webp") == (16, 21)
    assert tool.source_name("GTA6_map_z4_1_2.webp") is None and tool.source_name("GTA6_map_z6_1_2.png") is None
    assert list(tool.spans(0, 2048, 2048)) == [0] and list(tool.spans(2000, 2100, 2048)) == [0, 1]
    # --zip: the wiki's tiles from a zip, wherever they sit in it; other files are ignored.
    import zipfile

    archive = tmp_path / "tiles.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("gtadb/GTA6_map_z6_3_4.webp", b"RIFF....WEBP")
        z.writestr("CREDITS.txt", "gtadb.org")
    unpacked = tool.from_zip(archive, tmp_path / "cache")
    assert list(unpacked) == [(3, 4)] and unpacked[(3, 4)].read_bytes() == b"RIFF....WEBP"

    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "gta6", packs / "gta6")
    styles = packs / "gta6" / "map-styles.yaml"
    styles.write_text("leonida:\n  - {id: night, default: true, tiles: {url: 'night/{z}/{x}_{y}.png'}}\n")
    styles.write_text(tool.styles_yaml(styles.read_text()))  # keeps the server's other styles
    tile = packs / "gta6" / "assets" / "gtadb" / "3" / "40_52.webp"
    tile.parent.mkdir(parents=True)
    tile.write_bytes(b"RIFF....WEBP")
    c = TestClient(create_app(packs, tmp_path / "db.sqlite"))
    leonida = c.get("/api/games/gta6/modes/story").json()["maps"][0]
    assert leonida["kind"] == "image"
    detailed, night = leonida["styles"]
    assert detailed["id"] == "detailed" and detailed["default"] and detailed["max_zoom"] == tool.MAX_ZOOM
    assert detailed["url"] == "/api/games/gta6/assets/gtadb/{z}/{x}_{y}.webp"
    assert night["id"] == "night" and not night["default"]  # the tool's style is the one shown
    assert c.get("/api/games/gta6/assets/gtadb/3/40_52.webp").status_code == 200
    # In a pack, at most one style is the default, and max_zoom is a whole number.
    game = yaml.safe_load((packs / "gta6" / "game.yaml").read_text())
    game["maps"][0]["styles"] = [{"id": "a", "default": True, "tiles": {"url": "a/{z}/{x}_{y}.png"}},
                                 {"id": "b", "default": True, "tiles": {"url": "b/{z}/{x}_{y}.png"}}]
    (packs / "gta6" / "game.yaml").write_text(yaml.safe_dump(game))
    with pytest.raises(PackError, match="only one style can be the default"):
        load_game(packs / "gta6")
    game["maps"][0]["styles"] = [{"id": "a", "tiles": {"url": "a/{z}/{x}_{y}.png", "max_zoom": 2.5}}]
    (packs / "gta6" / "game.yaml").write_text(yaml.safe_dump(game))
    with pytest.raises(PackError, match="max_zoom must be a whole number"):
        load_game(packs / "gta6")



def test_checklist_locations_are_checked_and_served(tmp_path):
    lists = {"story": STORY}
    write_game(tmp_path / "packs", checklists={"main": lists})
    where = tmp_path / "packs/valley/main/checklists/story.locations.json"
    item = STORY["sections"][0]["items"][0]["id"]
    where.write_text(json.dumps({item: [[-50, 60], [-51.5, 61]]}))
    c = TestClient(create_app(tmp_path / "packs", tmp_path / "db.sqlite"))
    story = next(l for l in c.get(BASE).json()["checklists"] if l["id"] == "story")
    assert story["located"] == [item]
    r = c.get(f"{BASE}/locations/story/{item}").json()
    assert r["points"] == [[-50, 60], [-51.5, 61]] and r["map"]
    assert c.get(f"{BASE}/locations/story/nope").status_code == 404
    where.write_text(json.dumps({"nope": [[1, 2]]}))
    with pytest.raises(PackError, match="unknown item 'nope'"):
        load_game(tmp_path / "packs/valley")


def test_rdr2_compendium_locations():
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    located = {c.id: set(c.located) for c in mode.checklists.values() if c.located}
    assert set(located) == {"animals", "horses", "plants"}
    assert {"nine-banded-armadillo", "grizzly-bear"} <= located["animals"] and "mustang" in located["horses"]


def test_game_theme_is_checked_and_served(tmp_path):
    write_game(tmp_path / "packs", game={**GAME, "theme": {"bg": "#101010", "accent": "#E05A4E"}})
    c = TestClient(create_app(tmp_path / "packs", tmp_path / "db.sqlite"))
    assert c.get(BASE).json()["game"]["theme"] == {"bg": "#101010", "accent": "#e05a4e"}
    with pytest.raises(PackError, match="theme: unknown colour 'glow'"):
        load_game(write_game(tmp_path / "bad1", game={**GAME, "theme": {"glow": "#ffffff"}}))
    with pytest.raises(PackError, match="theme.accent must be a #rrggbb colour"):
        load_game(write_game(tmp_path / "bad2", game={**GAME, "theme": {"accent": "red"}}))
    for game in ("rdr1", "rdr2", "stardew", "gta5", "gta6"):
        assert set(load_game(REPO_PACKS / game).theme) == {"bg", "panel", "panel_2", "border", "text", "muted",
                                                           "accent", "on_accent"}



def test_rdr2_legendary_animals_tick_from_the_compendium_or_their_pelt(tmp_path, monkeypatch):
    from cairn import saves

    key = bytes(range(64, 96))
    monkeypatch.setenv("CAIRN_RDR2_SAVE_KEY", key.hex())
    mode = load_game(REPO_PACKS / "rdr2").modes["story"]
    white = mode.checklists["animals"].items()
    white = next(i for i in white if i.id == "legendary-white-bison")
    assert white.implies == ["marker:legendary_animals/white-buffalo"]
    wolf_pelt = int(mode.markers["marker:legendary_animals/wolf"].save.split(":")[1], 16)
    save = make_rdr2_save(key, {}, compendium={int(white.save.split(":")[1], 16): 1}, items={wolf_pelt: 1})
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    added = set(c.post("/api/games/rdr2/modes/story/sync/save?name=SRDR30000", content=save).json()["added"])
    assert {"check:animals/legendary-white-bison", "marker:legendary_animals/white-buffalo",
            "marker:legendary_animals/wolf"} <= added


def test_map_scale_is_optional_and_checked(tmp_path):
    """metres_per_unit lets "What's left near here" give distances; maps without it give directions only."""
    from cairn.packs import PackError, load_game as load

    world = load(REPO_PACKS / "rdr2").maps["world"]
    assert world.metres_per_unit == pytest.approx(1 / 0.01552, rel=1e-3)
    c = TestClient(create_app(REPO_PACKS, tmp_path / "db.sqlite"))
    assert c.get("/api/games/rdr2/modes/story").json()["maps"][0]["metres_per_unit"] == world.metres_per_unit
    assert load(write_game(tmp_path / "a")).maps["farm"].metres_per_unit is None
    game = {**GAME, "maps": [{**GAME["maps"][0], "metres_per_unit": 0}, *GAME["maps"][1:]]}
    with pytest.raises(PackError, match="metres_per_unit must be a positive number"):
        load(write_game(tmp_path / "b", game=game))


def test_category_icons_are_checked_and_exist(tmp_path):
    """A category may name a pin icon; every icon a pack names is drawn in web/icons.js."""
    import re

    from cairn.packs import PackError, load_game as load

    drawn = set(re.findall(r"^  ([a-z0-9_-]+): '", (REPO_PACKS.parent / "web" / "icons.js").read_text(), re.M))
    used = {}
    for game_dir in sorted(p for p in REPO_PACKS.iterdir() if (p / "game.yaml").exists()):
        for mode in load(game_dir).modes.values():
            used.update({f"{game_dir.name}/{mode.id}/{c.id}": c.icon for c in mode.categories.values() if c.icon})
    assert used and set(used.values()) <= drawn, set(used.values()) - drawn
    assert used["rdr2/story/wilderness_chests"] == "chest"
    mode = {**MODE, "categories": [{**MODE["categories"][0], "icon": "Not An Icon"}, *MODE["categories"][1:]]}
    with pytest.raises(PackError, match="icon must be an icon name"):
        load(write_game(tmp_path / "a", modes={"main": (mode, MARKERS)}))


def test_gta5_achievements_split_between_story_and_online():
    game = load_game(REPO_PACKS / "gta5")
    assert game.platforms["steam"]["app_id"] == 3240220
    names = {m: set(game.modes[m].steam_items()) for m in ("story", "online")}
    assert len(names["story"]) == 43 and len(names["online"]) == 34
    assert not names["story"] & names["online"]
    assert {"ACH00", "ACH11", "ACHR10"} <= names["story"]
    assert {"ACH30", "ACHH1", "ACHGO5"} <= names["online"]


def test_steam_achievement_importer_strips_prefix_and_names_the_game(tmp_path):
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"game": {"gameName": "Charm", "availableGameStats": {"achievements": [
        {"name": "A1", "displayName": "Story one", "description": "Do a story thing."},
        {"name": "O1", "displayName": "Online one", "description": "GTA Online: Do an online thing."},
        {"name": "O2", "displayName": "Hidden online", "hidden": 1},
    ]}}}))
    tool = REPO_PACKS.parent / "tools" / "import_steam_achievements.py"
    subprocess.run([sys.executable, str(tool), str(schema), str(tmp_path / "online"), "--only-names", "O1,O2",
                    "--strip-prefix", "GTA Online:", "--game-name", "Grand Theft Auto V"], check=True, capture_output=True)
    text = (tmp_path / "online" / "checklists" / "achievements.yaml").read_text()
    assert "Grand Theft Auto V (GetSchemaForGame)" in text and "Charm" not in text
    items = yaml.safe_load(text)["sections"][0]["items"]
    assert items == [{"id": "o1", "name": "Online one", "steam": "O1", "notes": "Do an online thing."},
                     {"id": "o2", "name": "Hidden online", "steam": "O2", "secret": True}]


def test_gta5_completion_entries_tick_from_their_checklists():
    from cairn.progress import with_needs
    mode = load_game(REPO_PACKS / "gta5").modes["story"]
    items = mode.checklists["completion"].items()
    assert len(items) == 58 and len(mode.checklists["completion"].sections[1].items) == 24
    flights = {f"check:under-the-bridge/under-{n:02d}" for n in range(1, 26)}
    flights |= {f"check:knife-flights/knife-{n:02d}" for n in range(1, 9)}
    done = with_needs(mode, flights | {"check:store-robberies/store-07"})
    assert {"check:completion/under-the-bridge", "check:completion/knife-flights",
            "check:completion/store-robbery"} <= done
    assert "check:completion/stunt-jumps" not in done
    jumps = {f"check:stunt-jumps/jump-{n:02d}" for n in range(1, 26)}
    assert "check:completion/stunt-jumps" in with_needs(mode, jumps)
    assert "check:completion/stunt-jumps" not in with_needs(mode, jumps - {"check:stunt-jumps/jump-01"})
    parts = {f"check:spaceship-parts/part-{n:02d}" for n in range(1, 51)}
    assert "check:completion/spaceship-parts" in with_needs(mode, parts)
    sizes = {"letter-scraps": 50, "spaceship-parts": 50, "stunt-jumps": 50, "epsilon-tracts": 10,
             "nuclear-waste": 30, "submarine-pieces": 30, "peyote-plants": 34, "under-the-bridge": 50,
             "knife-flights": 15, "monkey-mosaics": 50, "store-robberies": 19}
    assert {c: len(mode.checklists[c].items()) for c in sizes} == sizes
    assert [s.id for s in mode.checklists["peyote-plants"].sections] == ["plants", "golden"]


def test_gta5_collectibles_importer_reads_the_wiki_tables(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_gta5_collectibles",
                                                  REPO_PACKS.parent / "tools" / "import_gta5_collectibles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = "".join(f"|-\n|{n}<br>[[File:J{n}.png|center|200px]]\n|Ramp [[Road|road]] {n}.\n"
                   f"|[[Area (HD Universe)|Area]]<br>[[File:M{n}.png]]\n|Land {{{{Small|(far)}}}}.\n" for n in range(1, 51))
    jumps = mod.stunt_jumps("{| class=x\n!#\n" + rows + "|-\n|}\n")
    assert len(jumps) == 50
    assert jumps[0] == {"id": "jump-01", "name": "Stunt jump 1: Area", "notes": "Ramp road 1. Land: Land (far)."}
    with pytest.raises(SystemExit, match="expected rows 1-50"):
        mod.stunt_jumps("{| class=x\n" + rows.replace("|7<br>", "|8<br>") + "|}\n")


def test_gta5_strangers_and_freaks_importer_splits_by_protagonist():
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_gta5_strangers",
                                                  REPO_PACKS.parent / "tools" / "import_gta5_strangers.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    head = "{| class=x\n!Character\n!Missions\n!Description\n!Unlocked\n!Locations\n"
    def row(colour, name, first=False):
        lead = '|rowspan="2" style="x"|Person\n' if first else ""
        where = '|rowspan="2" style="x"|<span>[[Pier|The pier]]</span>\n' if first else ""
        return (f"|-\n{lead}|style=\"background: {colour};\"|'''[[{name}|<span>{name}</span>]]'''\n"
                f"|style=\"x\"|Do [[a thing]].\n|style=\"x\"|After [[The Third Way]]\n{where}")
    page = ("==Person==\n" + head + row("#6db7d1", "Talk", True) + row("#fea252", "Walk") + "|}\n==Cut Missions==\n")
    mod.EXPECTED = {"michael": 1, "trevor": 1}
    got = mod.missions(page)
    assert [i["name"] for i in got["michael"]] == ["Person: Talk"]
    assert got["trevor"][0]["notes"] == ("Do a thing. Unlocked: After the last story mission, in some endings. "
                                         "Location: The pier.")
    mode = load_game(REPO_PACKS / "gta5").modes["story"]
    sections = mode.checklists["strangers-and-freaks"].sections
    assert [(s.id, len(s.items)) for s in sections] == [("michael", 12), ("trevor", 29)]


def test_gta5_map_pins_are_their_checklist_entries():
    game = load_game(REPO_PACKS / "gta5")
    assert list(game.maps) == ["world"] and game.modes["online"].maps == ["world"]
    mode = game.modes["story"]
    owned = {c.markers: c for c in mode.checklists.values() if c.markers}
    assert set(owned) == {"letter_scraps", "spaceship_parts", "epsilon_tracts", "nuclear_waste", "submarine_pieces",
                          "under_the_bridge", "knife_flights", "monkey_mosaics", "store_robberies"}
    for cat, checklist in owned.items():
        pins = {m.id for m in mode.markers.values() if m.category == cat}
        assert pins == {i.id for i in checklist.items()}, cat  # every entry has exactly its own pin
    (lo_lat, lo_lng), (hi_lat, hi_lng) = game.maps["world"].bounds
    assert all(lo_lat < m.lat < hi_lat and lo_lng < m.lng < hi_lng for m in mode.markers.values())
    assert sum(1 for m in mode.markers.values() if m.category == "stunt_jump_spots") == 50


def test_gta5_online_checklists_and_pins():
    game = load_game(REPO_PACKS / "gta5")
    mode = game.modes["online"]
    sizes = {"action-figures": 100, "playing-cards": 54, "signal-jammers": 50, "movie-props": 10, "media-sticks": 9,
             "ld-organics": 100, "snowmen": 25, "stunt-jumps": 50, "store-robberies": 20, "achievements": 34}
    assert {c: len(ch.items()) for c, ch in mode.checklists.items()} == sizes
    owned = {c.markers: c for c in mode.checklists.values() if c.markers}
    assert set(owned) == {"stunt_jumps", "store_robberies"}
    for cat, checklist in owned.items():
        assert {m.id for m in mode.markers.values() if m.category == cat} == {i.id for i in checklist.items()}, cat
    daily = [m for m in mode.markers.values() if m.category.startswith("ls_tag_")]
    assert len(daily) == 60
    (lo_lat, lo_lng), (hi_lat, hi_lng) = game.maps["world"].bounds
    assert all(lo_lat < m.lat < hi_lat and lo_lng < m.lng < hi_lng for m in mode.markers.values())
    # Online's stunt jumps are Story's: the same 50 places, drawn on the two editions' map images.
    story = sorted((m.lat, m.lng) for m in game.modes["story"].markers.values() if m.category == "stunt_jump_spots")
    assert sorted((m.lat, m.lng) for m in mode.markers.values() if m.category == "stunt_jumps") == story


def test_gta5_online_importer_groups_spots_by_collectible():
    import importlib.util
    import sys as _sys
    tools = str(REPO_PACKS.parent / "tools")
    _sys.path.insert(0, tools)
    try:
        spec = importlib.util.spec_from_file_location("import_gta5_online", f"{tools}/import_gta5_online.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        _sys.path.remove(tools)
    mixes = "".join(f"|-\n|Mix {n}\n|At [[Place {n}]].\n|[[File:P{n}.png]]\n|[[File:M{n}.png]]\n" for n in range(1, 9))
    page = ("==Locations==\n{| class=x\n|-\n!Mix\n!Location Description\n!Image\n!Map\n" + mixes +
            '|-\n|rowspan="2" |Artist<br />Song\n|On a [[roof]].\n|x\n|y\n|-\n|In a bar.\n|x\n|y\n|}\n')
    sticks = mod.media_sticks(page)
    assert len(sticks) == 9 and sticks[0] == {"id": "stick-1", "name": "Media stick: Mix 1", "notes": "At Place 1."}
    assert sticks[8] == {"id": "stick-9", "name": "Media stick: Artist: Song", "notes": "In one of: on a roof; in a bar."}
    with pytest.raises(SystemExit, match="expected 9 mixes"):
        mod.media_sticks(page.replace("|Mix 2\n", "|Mix 1\n"))


def test_gta6_checklists_from_gtavimap():
    game = load_game(REPO_PACKS / "gta6")
    assert not game.platforms
    # One map: the wiki's overview image, loaded from the wiki, never copied into the repo.
    [leonida] = game.maps.values()
    assert leonida.kind == "image" and leonida.url.startswith("https://static.wikia.nocookie.net/")
    assert "gtadb.org" in leonida.attribution and "CC BY 4.0" in leonida.attribution
    mode = game.modes["story"]
    sizes = {"cocaine-flamingos": 125, "doubloons": 99, "luxury-watches": 39, "collectible-cards": 482,
             "magazines": 45, "waink-scans": 108, "geographies-of-trash": 112, "diving": 40, "odds-and-ends": 30,
             "stunt-jumps": 130, "base-jumps": 25, "knife-flights": 40, "under-the-bridges": 202}
    assert {c: len(ch.items()) for c, ch in mode.checklists.items()} == sizes
    assert len(mode.checklists["collectible-cards"].sections) == 18
    # Every entry is a pin on the map, in the category its checklist owns, inside the image.
    for checklist in mode.checklists.values():
        cat = checklist.id.replace("-", "_")
        assert mode.categories[cat].tracked is False
        pins = {k.split("/", 1)[1]: v for k, v in mode.markers.items() if k.startswith(f"marker:{cat}/")}
        assert set(pins) == {i.id for i in checklist.items()}, checklist.id
        assert all(-3313 <= p.lat <= 0 and 0 <= p.lng <= 2560 for p in pins.values()), checklist.id
        # A pin's popup says what its entry says (the nearest area, and where exactly when known).
        notes = {i.id: i.notes for i in checklist.items()}
        assert all(p.notes == notes[k] and "Near " in p.notes for k, p in pins.items()), checklist.id
    card = mode.markers["marker:collectible_cards/card-narcos-beck-r-heffer-teal"]
    assert card.notes == "Near Downtown. Check the end of the west bench at Courthouse station."
    assert "[[" not in "".join(m.notes for m in mode.markers.values())
    # Ids are GTAVIMap's keys, so pins added later can be tied to their entries.
    assert {i.id for i in mode.checklists["cocaine-flamingos"].items()} == {f"flamingo-{n:03d}" for n in range(1, 126)}
    for checklist in mode.checklists.values():
        for sec in checklist.sections:
            names = [i.name for i in sec.items]
            assert len(names) == len(set(names)), (checklist.id, sec.id)


def test_gta6_importer_names_entries_by_nearest_area(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_gta6_gtavimap",
                                                  REPO_PACKS.parent / "tools" / "import_gta6_gtavimap.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "en.json").write_text(json.dumps({"base.watch_a.name": "Watch", "base.Watch_B.name": "Watch",
                                                  "base.watch_a.desc": "On a shelf.",
                                                  "base.Watch_B.hint": "Look under the  table. If it's locked, see "
                                                                       "this [[Easter egg]]. The [[pin|marker]] is close."}))
    (tmp_path / "regions.json").write_text(json.dumps([{"key": "districts", "markers": [
        {"title": "Leonida", "x": 0, "y": 0, "importance": "major"},
        {"title": "Downtown", "x": 10, "y": 10}, {"title": "Ocean Beach", "x": 100, "y": 0}]}]))
    (tmp_path / "native-w.json").write_text(json.dumps([{"key": "g", "markers": [
        {"key": "watch_a", "x": 1, "y": 1}, {"key": "Watch_B", "x": 90, "y": 5}]}]))
    d = mod.Data(tmp_path)
    assert mod.entries(d, "w", "g", expected=2) == [
        {"id": "watch-a", "name": "Watch (Downtown)", "notes": "On a shelf. Near Downtown.", "_pos": mod.pin({"x": 1, "y": 1})},
        {"id": "watch-b", "name": "Watch (Ocean Beach)",
         "notes": "Near Ocean Beach. Look under the table. The marker is close.", "_pos": mod.pin({"x": 90, "y": 5})}]
    # In-game metres onto the overview image: the wiki map's origin is (-12288, -10240) m, 2 units a metre.
    assert mod.pin({"x": -12288, "y": -10240}) == [round(-45056 / 13.6, 2), 0.0]
    assert mod.pin({"x": 0, "y": 0}) == [round(-24576 / 13.6, 2), round(24576 / 13.6, 2)]
    assert [e["name"] for e in mod.entries(d, "w", "g", "Thing")] == ["Thing 1", "Thing 2"]
    with pytest.raises(SystemExit, match="expected 3 markers"):
        mod.entries(d, "w", "g", expected=3)


def test_gta5_map_pins_importer_places_and_matches_pins():
    import importlib.util
    import sys as _sys
    tools = str(REPO_PACKS.parent / "tools")
    _sys.path.insert(0, tools)
    try:
        spec = importlib.util.spec_from_file_location("import_gta5_map_pins", f"{tools}/import_gta5_map_pins.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        _sys.path.remove(tools)
    # The two wiki map images are one image, the smaller cropped from the larger.
    assert mod.to_units("SouthernSanAndreas-GTAV-Map.jpg", 2000, 5000) == \
        mod.to_units("SouthernSanAndreas-GTAV-BoundedMap.jpg", 2000 - 1124, 8192 - 5000 - 256)
    # The GTA Online edition's map image is a redraw of the full one in the same frame.
    assert mod.to_units("SouthernSanAndreas-GTAOe-Map.jpg", 2000, 5000) == \
        mod.to_units("SouthernSanAndreas-GTAV-Map.jpg", 2000, 5000)
    with pytest.raises(SystemExit, match="uncalibrated"):
        mod.to_units("Other.jpg", 0, 0)
    table = [["1", "Here", "[[File:A-1.png|200px]]", "x"], ["2", "There", "[[File:A 2.png|200px]]", "y"]]
    m = {"title": "Map:T", "mapImage": "SouthernSanAndreas-GTAV-Map.jpg", "markers": [
        {"id": "1", "position": [4000, 4000], "popup": {"description": "Location: [[X]]<br/>[[File:A_2.png|250px]]"}},
        {"id": "2", "position": [4100, 4000], "popup": {"description": "[[File:a-1.png|250px]]"}}]}
    got = mod.matched_by_photo(m, table, "p")
    assert set(got) == {"p-01", "p-02"} and got["p-01"][1] > got["p-02"][1]
    m["markers"][1]["popup"]["description"] = "[[File:A_2.png]]"
    with pytest.raises(SystemExit, match="two pins"):
        mod.matched_by_photo(m, table, "p")


class FakeMicrosoft:
    """Stands in for Microsoft's token endpoint and Graph: one OneDrive holding `files`."""

    def __init__(self, files: dict[str, bytes]):
        from cairn import onedrive as od

        self.od = od
        self.files = files  # path under the drive root -> contents
        self.etags = {p: "e1" for p in files}
        self.challenge = None  # the PKCE challenge from the sign-in URL the browser was sent to
        self.refresh_ok = True
        self.downloads = 0
        self.tokens_issued = 0

    def _tokens(self) -> dict:
        self.tokens_issued += 1
        return {"access_token": f"at{self.tokens_issued}", "refresh_token": f"rt{self.tokens_issued}",
                "expires_in": 3600}

    def post_form(self, url, form):
        assert form["client_id"] == "app-id" and "/tenant-x/oauth2/v2.0/" in url
        if form["grant_type"] == "authorization_code":
            import base64
            import hashlib

            assert form["scope"] == "Files.Read offline_access"
            assert form["redirect_uri"] == "http://testserver/auth/onedrive/callback"
            # PKCE: only the server that made the challenge knows the verifier.
            made = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=")
            if form["code"] != "good-code" or made.decode() != self.challenge:
                raise self.od.OneDriveError("bad code", "invalid_grant")
            return self._tokens()
        assert form["grant_type"] == "refresh_token" and form["refresh_token"].startswith("rt")
        if not self.refresh_ok:
            raise self.od.OneDriveError("expired", "invalid_grant")
        return self._tokens()

    def _item(self, path):
        return {"name": path.rsplit("/", 1)[-1], "eTag": self.etags[path], "size": len(self.files[path]),
                "file": {}, "lastModifiedDateTime": f"2026-12-0{len(self.etags[path])}T00:00:00Z",
                "@microsoft.graph.downloadUrl": "https://download.example/" + path}

    def get_json(self, url, token):
        from urllib.parse import unquote

        assert token.startswith("at")
        if url.endswith("/me/drive?$select=owner"):
            return {"owner": {"user": {"displayName": "Player One"}}}
        path = unquote(url.split("/me/drive/root:/", 1)[1])
        if path.endswith(":/children?$top=999"):
            folder = path.removesuffix(":/children?$top=999")
            kids = [p for p in self.files if p.rsplit("/", 1)[0] == folder]
            if not kids:
                raise self.od.OneDriveError("not found", "itemNotFound")
            return {"value": [{k: v for k, v in self._item(p).items() if not k.startswith("@")} for p in kids]}
        if path not in self.files:
            raise self.od.OneDriveError("not found", "itemNotFound")
        return self._item(path)

    def get_bytes(self, url, limit, token=None):
        from urllib.parse import unquote

        self.downloads += 1
        if url.startswith("https://download.example/"):
            assert token is None  # pre-authenticated: the token isn't sent there
            return self.files[url.removeprefix("https://download.example/")]
        assert token.startswith("at") and url.endswith(":/content")  # Graph's own download
        return self.files[unquote(url.split("/me/drive/root:/", 1)[1]).removesuffix(":/content")]


FOLDER = "Documents/Rockstar Games/Red Dead Redemption/Profiles/ABC"


def onedrive_app(tmp_path, monkeypatch, files):
    key = bytes(range(32, 64))
    monkeypatch.setenv("CAIRN_RDR1_SAVE_KEY", key.hex())
    monkeypatch.delenv("CAIRN_SECRET_KEY", raising=False)
    ms = FakeMicrosoft({f"{FOLDER}/{n}": (make_rdr1_save(key, m) if isinstance(m, list) else m)
                        for n, m in files.items()})
    app = create_app(REPO_PACKS, tmp_path / "db.sqlite", onedrive_client="app-id", onedrive_tenant="tenant-x",
                     onedrive_http=ms, onedrive_minutes=0)
    return TestClient(app), app, ms


def onedrive_login(c, ms, back="rdr1/story"):
    """Start a sign-in; returns the state Microsoft would send back."""
    r = c.get(f"/auth/onedrive/login?back={back}", follow_redirects=False)
    assert r.status_code == 302
    url = urllib.parse.urlsplit(r.headers["location"])
    assert url.netloc == "login.microsoftonline.com" and url.path == "/tenant-x/oauth2/v2.0/authorize"
    q = dict(urllib.parse.parse_qsl(url.query))
    assert q["client_id"] == "app-id" and q["response_type"] == "code" and q["code_challenge_method"] == "S256"
    assert q["scope"] == "Files.Read offline_access" and q["redirect_uri"] == "http://testserver/auth/onedrive/callback"
    ms.challenge = q["code_challenge"]
    return q["state"]


def onedrive_result(r):
    assert r.status_code == 303
    url = urllib.parse.urlsplit(r.headers["location"])
    return urllib.parse.parse_qs(url.query)["onedrive"][0], url.fragment


def connect_onedrive(c, ms):
    state = onedrive_login(c, ms)
    r = c.get(f"/auth/onedrive/callback?code=good-code&state={state}", follow_redirects=False)
    assert onedrive_result(r) == ("connected", "rdr1/story")
    status = c.get("/api/onedrive").json()
    assert status["connected"] and status["account"]["name"] == "Player One"


def test_onedrive_sign_in_is_tied_to_the_browser_and_used_once(tmp_path, monkeypatch):
    c, app, ms = onedrive_app(tmp_path, monkeypatch, {"SRDR10015": [1]})
    state = onedrive_login(c, ms, back="../evil")
    # A state this browser didn't start (no cookie, or another value) is refused.
    other = TestClient(app)
    assert onedrive_result(other.get(f"/auth/onedrive/callback?code=good-code&state={state}",
                                     follow_redirects=False))[0] == "expired"
    assert onedrive_result(c.get("/auth/onedrive/callback?code=good-code&state=forged",
                                 follow_redirects=False))[0] == "expired"
    # Microsoft's refusal comes back as a fixed code (its text only goes to the log).
    state = onedrive_login(c, ms)
    r = c.get(f"/auth/onedrive/callback?error=access_denied&error_description=AADSTS53003:+blocked&state={state}",
              follow_redirects=False)
    assert onedrive_result(r) == ("blocked", "rdr1/story")
    state = onedrive_login(c, ms)
    r = c.get(f"/auth/onedrive/callback?error=invalid_request&error_description=AADSTS50194:+single&state={state}",
              follow_redirects=False)
    assert onedrive_result(r)[0] == "tenant"
    # A code that doesn't go with this sign-in's PKCE verifier fails; a state can't be used twice.
    state = onedrive_login(c, ms, back="../evil")
    ms.challenge = "someone-else"
    r = c.get(f"/auth/onedrive/callback?code=good-code&state={state}", follow_redirects=False)
    assert onedrive_result(r) == ("failed", "")  # an odd back link is dropped
    assert c.get("/api/onedrive").json()["connected"] is False
    c.cookies.set("cairn_onedrive", state)
    assert onedrive_result(c.get(f"/auth/onedrive/callback?code=good-code&state={state}",
                                 follow_redirects=False))[0] == "expired"


def test_onedrive_off_unless_configured(client):
    assert client.get("/api/config").json()["onedrive"] is False
    assert client.get("/api/onedrive").json() == {"enabled": False}
    assert client.get("/auth/onedrive/login").status_code == 400


def test_onedrive_connects_and_imports_a_pinned_save_only_when_it_changes(tmp_path, monkeypatch):
    c, app, ms = onedrive_app(tmp_path, monkeypatch, {"SRDR10015": [1, 2], "SRDR10016": [1, 2, 3]})
    base = "/api/games/rdr1/modes/story"
    assert c.get("/api/config").json()["onedrive"] is True
    # A link needs a connection first.
    assert c.put(base + "/onedrive", json={"folder": FOLDER, "file": "SRDR10015"}).status_code == 400
    connect_onedrive(c, ms)

    # The refresh token is stored encrypted, in its own table, with the key outside the database.
    import sqlite3
    stored = sqlite3.connect(tmp_path / "db.sqlite").execute("SELECT token FROM onedrive_accounts").fetchone()[0]
    # (Not a substring check: a random ciphertext can contain "rt1" by chance.)
    from cryptography.fernet import Fernet
    key = (tmp_path / "cairn-secret.key").read_bytes().strip()
    assert stored != "rt1" and Fernet(key).decrypt(stored.encode()) == b"rt1"
    assert "onedrive" not in json.dumps(c.get("/api/backup").json())

    assert c.put(base + "/onedrive", json={"folder": "../x", "file": "SRDR10015"}).status_code == 400
    assert c.put(base + "/onedrive", json={"folder": FOLDER, "file": "a/b"}).status_code == 400
    r = c.put(base + "/onedrive", json={"folder": "/" + FOLDER + "/", "file": "SRDR10015", "tz": 0})
    assert r.json()["onedrive"]["folder"] == FOLDER
    assert c.get(base + "/progress").json()["save"]["onedrive"]["file"] == "SRDR10015"

    # The background check imports the pinned file (not the newer one beside it)...
    app.state.sync_onedrive()
    done = set(c.get(base + "/progress").json()["done"])
    assert "check:story/exodus-in-america" in done and "check:story/new-friends-old-problems" in done
    assert c.get(base + "/progress").json()["save"]["last_import"]["found"] == 2
    assert ms.downloads == 1
    # ...and leaves it alone until its eTag changes.
    app.state.sync_onedrive()
    assert ms.downloads == 1
    ms.etags[f"{FOLDER}/SRDR10015"] = "e2"
    app.state.sync_onedrive()
    assert ms.downloads == 2

    # "Check now" always fetches.
    r = c.post(base + "/sync/onedrive")
    assert r.status_code == 200, r.text
    assert r.json()["file"] == "SRDR10015" and r.json()["onedrive"]["error"] is None


def test_onedrive_pattern_picks_the_newest_matching_save(tmp_path, monkeypatch):
    c, app, ms = onedrive_app(tmp_path, monkeypatch, {"SRDR10015": [1], "SRDR10016": [1, 2, 3], "notes.txt": b"x"})
    base = "/api/games/rdr1/modes/story"
    connect_onedrive(c, ms)
    ms.etags[f"{FOLDER}/SRDR10016"] = "e22"  # modified later than the others
    c.put(base + "/onedrive", json={"folder": FOLDER, "file": "SRDR1*"})
    r = c.post(base + "/sync/onedrive").json()
    assert r["file"] == "SRDR10016" and r["found"] == 3


def test_onedrive_problems_are_shown_not_raised(tmp_path, monkeypatch):
    c, app, ms = onedrive_app(tmp_path, monkeypatch, {"SRDR10015": b"not a save"})
    base = "/api/games/rdr1/modes/story"
    connect_onedrive(c, ms)
    c.put(base + "/onedrive", json={"folder": FOLDER, "file": "SRDR19999"})
    app.state.sync_onedrive()  # a missing file is recorded, not raised
    assert "isn't in" in c.get(base + "/progress").json()["save"]["onedrive"]["error"]
    assert c.post(base + "/sync/onedrive").status_code == 424

    c.put(base + "/onedrive", json={"folder": FOLDER, "file": "SRDR10015"})
    assert c.post(base + "/sync/onedrive").status_code == 400  # not a readable save
    assert c.get(base + "/progress").json()["save"]["onedrive"]["error"]

    # Microsoft ending the sign-in shows on the account, and a new access token is needed for it.
    ms.refresh_ok = False
    app2 = create_app(REPO_PACKS, tmp_path / "db.sqlite", onedrive_client="app-id", onedrive_tenant="tenant-x",
                      onedrive_http=ms, onedrive_minutes=0)
    c2 = TestClient(app2)
    assert c2.post(base + "/sync/onedrive").status_code == 424
    assert "connect OneDrive again" in c2.get("/api/onedrive").json()["account"]["error"]

    # Disconnecting forgets the sign-in and the link; clearing the folder only the link.
    assert c2.delete("/api/onedrive").json()["connected"] is False
    assert c2.get(base + "/progress").json()["save"]["onedrive"] is None


def test_onedrive_routes_need_sign_in_when_sign_in_is_on(tmp_path, monkeypatch, packs):
    monkeypatch.setenv("CAIRN_ONEDRIVE_CLIENT_ID", "app-id")
    c = TestClient(auth_app(packs, tmp_path / "c.db", FakeOpenID(), steam_fetch=FakeSteam()))
    assert c.get("/api/onedrive").status_code == 401
    # Starting a sign-in needs a Cairn session: without one it goes back to the sign-in page.
    app = auth_app(packs, tmp_path / "d.db", FakeOpenID(), steam_fetch=FakeSteam())
    r = TestClient(app, base_url=PUBLIC).get("/auth/onedrive/login", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    # Opened on another host (a LAN address), it first moves to the public one, where the cookie must live.
    r = TestClient(app).get("/auth/onedrive/login?back=valley/main", follow_redirects=False)
    assert r.headers["location"] == PUBLIC + "/auth/onedrive/login?hop=1&back=valley/main"
    # Signed in: off to Microsoft, returning to the public address, with a __Host- state cookie.
    friend = signed_in(app, FRIEND)
    r = friend.get("/auth/onedrive/login", follow_redirects=False)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))
    assert q["redirect_uri"] == PUBLIC + "/auth/onedrive/callback"
    assert "__Host-cairn_onedrive=" in r.headers["set-cookie"] and "secure" in r.headers["set-cookie"].lower()


def test_onedrive_download_keeps_the_token_off_the_redirect():
    """Graph's /content redirects to a storage URL: the bearer token must not follow it."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from cairn import onedrive as od

    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen[self.path] = self.headers.get("Authorization")
            if self.path == "/content":
                self.send_response(302)
                self.send_header("Location", "/blob")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"SAVE")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        assert od.Http().get_bytes(url + "/content", 100, "tok") == b"SAVE"
        assert seen == {"/content": "Bearer tok", "/blob": None}
        with pytest.raises(od.OneDriveError, match="too big"):
            od.Http().get_bytes(url + "/blob", 3)
    finally:
        server.shutdown()


def test_onedrive_folder_accepts_a_pasted_web_address():
    from cairn.onedrive import clean_folder

    web = ("https://contoso-my.sharepoint.com/my?id=%2Fpersonal%2Fpat%5Fcontoso%5Fcom%2FDocuments%2FDocuments"
           "%2FRockstar%20Games%2FRed%20Dead%20Redemption%202%2FProfiles%2F1234ABCD&share=x")
    assert clean_folder(web) == "Documents/Rockstar Games/Red Dead Redemption 2/Profiles/1234ABCD"
    assert clean_folder("https://contoso-my.sharepoint.com/personal/pat_contoso_com/Documents/Saves") == "Saves"
    assert clean_folder(" /Documents\\Saves/ ") == "Documents/Saves"
    for bad in ("https://example.com/whatever", "Documents/a?b", "../x", "https://contoso-my.sharepoint.com/my?id=%2Fpersonal%2Fp%2FDocuments%2F..%2Fx"):
        with pytest.raises(ValueError):
            clean_folder(bad)


def _uesp_page(dest, title, text, revid=1):
    import json as _json
    import re as _re
    name = _re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") + ".json"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / name).write_text(_json.dumps({"parse": {"title": title, "revid": revid, "wikitext": {"*": text}}}))


def test_skyrim_uesp_importer_builds_checklists(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_skyrim_uesp", REPO_PACKS.parent / "tools" / "import_skyrim_uesp.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    src = tmp_path / "uesp"
    _uesp_page(src, "Skyrim:Skill Books", "{|\n{{Book Normal|Sithis}}\n{{Book Normal|Warrior (book)}}\n|}", 7)
    _uesp_page(src, "Skyrim:Armor Artifacts",
               "==Dragon Priest Masks==\n===[[Skyrim:Krosis (item)|Krosis]]===\n{{Skyrim:Krosis (item)}}\n"
               "===[[Skyrim:Dukaan (item)|Dukaan]]{{DB}}===\n{{Skyrim:Dukaan (item)}}\n==Other==\n===[[Skyrim:Ebony Mail|Ebony Mail]]===\n")
    rows = "".join(f"|-\n| [[Skyrim:Riften|Riften]]<sup>†</sup> ([[:File:SR-a (before).jpg|image]]/<br>[[:File:b.jpg|image]])\n"
                   f"| [[Skyrim:Place {i}|Place {i}]], on a table.\n| [[Skyrim:A Quest|A Quest]]\n| {{{{ID|0007f9{i:02x}}}}}\n"
                   for i in range(24))
    _uesp_page(src, "Skyrim:No Stone Unturned", "intro\n{| class=\"wikitable\"\n! Location\n! Notes\n! Quest\n! RefID\n" + rows + "|}\n")
    book = "{{Game Book\n|id=0001AFEA\n|skill=Alteration\n|loc=* [[Skyrim:Hall|The Hall]] ([[Skyrim:Whiterun|Whiterun]]), on a shelf {{Map Link|x=1|y=2|zoom=17}}\n* [[Skyrim:Cave|Cave]]{{DB}}\n}}\n"
    # Sithis's template closes on the loc's own last line.
    _uesp_page(src / "pages", "Skyrim:Sithis", book.replace("Alteration", "Alchemy").replace("{{DB}}\n}}", "{{DB}}}}"))
    _uesp_page(src / "pages", "Skyrim:Warrior (book)", book)
    mask = "{{Artifact Summary\n|objectid=00061cb9\n}}\n[[Skyrim:Krosis (item)|Krosis]] is a mask found upon [[Skyrim:Shearpoint|Shearpoint]]. More text.<includeonly>x</includeonly>"
    _uesp_page(src / "pages", "Skyrim:Krosis (item)", mask)
    _uesp_page(src / "pages", "Skyrim:Dukaan (item)", mask.replace("Krosis", "Dukaan"))

    # Quest lines: an index page each (empty here unless the test needs it) and each quest's page.
    for _, _, page, _ in tool.QUESTLINES:
        _uesp_page(src, page, "")
    # Word walls: the shouts' index, a shout naming its walls, and each wall's place.
    _uesp_page(src, "Skyrim:Dragon Shouts", "{|\n{{Shout Entry|Storm Call}}\n{{Shout Entry|Call Dragon}}\n|}")
    _uesp_page(src / "pages", "Skyrim:Storm Call",
               "{{Shout Summary\n|word1=STRUN\n|location1=[[Skyrim:Forelhost|Forelhost]]\n|word2=Bah\n"
               "|location2=[[Skyrim:High Gate Ruins|High Gate Ruins]] (quest locked)\n"
               "|location3=Taught to you by [[Skyrim:Paarthurnax|Paarthurnax]]\n}}")
    _uesp_page(src / "pages", "Skyrim:Call Dragon",
               "{{Shout Summary\n|location1=[[Skyrim:High Hrothgar|High Hrothgar]] (all words learned together)\n}}")
    _uesp_page(src / "pages", "Skyrim:Forelhost",
               "{{Place Summary\n|region=[[Skyrim:The Rift|The Rift]]\n"
               "|location=Southeast of [[Skyrim:Riften|Riften]]<br>West of a beacon\n}}")
    _uesp_page(src / "pages", "Skyrim:High Gate Ruins", "{{Place Summary\n|region=The Pale\n}}")
    bold = "'''"
    stone_rows = "".join(f"|-\n| [[File:x.png]]\n| {bold}[[Skyrim:The {i} Stone|{{{{Anchor|The {i} Stone}}}}]]{bold}"
                         f"<br>{{{{Small|ID}}}}\n| ''Effect''\n"
                         f"| Near place {i}<br>Visible from afar. {{{{Map Link|The {i} Stone}}}}.\n" for i in range(13))
    _uesp_page(src, "Skyrim:Standing Stones", "{|class=wikitable\n! Icon !! Name !! Effect !! Location\n" + stone_rows + "|}")
    _uesp_page(src, "Skyrim:All-Maker Stones", "{|\n|-\n! Stone\n! Location\n|-\n![[Skyrim:Beast Stone|Beast Stone]]\n"
               "|West of [[Skyrim:Thirsk Mead Hall|Thirsk Mead Hall]] {{Map Link|Beast Stone|map=DB}}\n|x\n|}")
    # Dwarven ruins: the list, a place within one (::), and each ruin's place page.
    _uesp_page(src, "Skyrim:Dwarven Ruins", "intro\n:{{Place Link|Alftand}}\n:{{Place Link|Blackreach}}\n"
               "::{{Place Link|Debate Hall}}\n:{{Place Link|Nchardak}}\n")
    _uesp_page(src / "pages", "Skyrim:Alftand", "{{Place Summary\n|region=Winterhold (region)\n"
               "|location=Southwest of [[Skyrim:Winterhold|Winterhold]]\n}}")
    _uesp_page(src / "pages", "Skyrim:Blackreach", "{{Place Summary\n|region=Blackreach\n|location=Beneath Alftand\n}}")
    _uesp_page(src / "pages", "Skyrim:Debate Hall", "{{Place Summary\n|region=Blackreach\n}}")
    _uesp_page(src / "pages", "Skyrim:Nchardak", "{{Place Summary\n|region=Solstheim\n}}")
    # Orc strongholds and giant camps: lists like it (the first entry after a </noinclude>); a
    # stronghold's page gives no directions, so its description stands in.
    _uesp_page(src, "Skyrim:Orc Strongholds", "<noinclude>intro\n</noinclude>:{{Place Link|Plainhold}}<noinclude>\n"
               "==Blood-Kin==\nx</noinclude>")
    _uesp_page(src / "pages", "Skyrim:Plainhold", "{{Place Summary\n|region=The Reach\n"
               "|description=an Orc stronghold southeast of [[Skyrim:Markarth|Markarth]].\n}}")
    _uesp_page(src, "Skyrim:Giant Camps", "intro\n:{{Place Link|Rock Camp}}\n")
    _uesp_page(src, "Skyrim:Nordic Ruins", "intro\n:{{Place Link|Rock Barrow (place)}}\n")
    _uesp_page(src / "pages", "Skyrim:Rock Barrow (place)", "{{Place Summary\n|region=Whiterun Hold\n"
               "|location=West of [[Skyrim:Whiterun|Whiterun]]<br>North of a tower\n}}")
    _uesp_page(src, "Skyrim:Military Forts", "intro\n:{{Place Link|Rock Camp}}\n")
    _uesp_page(src, "Skyrim:Mines", "intro\n:{{Place Link|Town Mine}}\n")
    _uesp_page(src / "pages", "Skyrim:Town Mine", "{{Place Summary\n|region=Eastmarch\n"
               "|location=[[Skyrim:Darkwater Crossing|Darkwater Crossing]]\n}}")
    # Military camps: only what other pages include (<onlyinclude>); Other Places: only its Docks
    # and Lighthouses sections.
    _uesp_page(src, "Skyrim:Military Camps", "intro\n<onlyinclude>\n===Camps===\n:{{Place Link|Rock Camp}}"
               "</onlyinclude>\n===Unused Camps===\n:{{Place Link|Test Cell}}\n")
    _uesp_page(src, "Skyrim:Ships", "intro\n:{{Place Link|Rock Barrow (place)}}\n")
    _uesp_page(src, "Skyrim:Other Places", "<onlyinclude>\n==[[File:d.png|bottom]] Docks==\n:{{Place Link|Town Mine}}\n"
               "==[[File:l.png|bottom]] Lighthouses==\n:{{Place Link|Rock Camp}}\n==Cellars==\n"
               ":{{Place Link|Test Cell}}\n</onlyinclude>")
    # Daedric shrines, towers and camps: lists like the others. A location may break lines with
    # </br>, and one that isn't a bare place name ("Only accessible through...") gets no "In".
    _uesp_page(src, "Skyrim:Daedric Shrines", "intro\n<onlyinclude>\n:{{Place Link|Grove Shrine}}</onlyinclude>\n")
    _uesp_page(src / "pages", "Skyrim:Grove Shrine", "{{Place Summary\n|region=The Rift\n"
               "|location=Only accessible through [[Skyrim:Test Cave|Test Cave]]\n}}")
    _uesp_page(src, "Skyrim:Towers", "intro\n=== Imperial Towers ===\n:{{Place Link|Stone Tower|marker_icon=x.png}}\n")
    _uesp_page(src / "pages", "Skyrim:Stone Tower", "{{Place Summary\n|region=The Reach\n"
               "|location=West of [[Skyrim:Markarth|Markarth]]</br>East of a hill\n}}")
    _uesp_page(src, "Skyrim:Camps", "intro\n<onlyinclude>\n:{{Place Link|Rock Camp}}</onlyinclude>\n")
    _uesp_page(src, "Skyrim:Caves", "<noinclude>intro\n</noinclude>\n:{{Place Link|Town Mine}}\n")
    # Settlements: only the wanted level-3 sections (not its Orc strongholds or estates).
    _uesp_page(src, "Skyrim:Settlements", "<onlyinclude>\n===[[File:t.png|bottom]] Towns===\n:{{Place Link|Town Mine}}\n"
               "===[[File:o.png|bottom]] Orc Strongholds===\n:{{Place Link|Plainhold}}\n"
               "===[[File:s.png|bottom]] Shacks===\n:{{Place Link|Rock Camp}}</onlyinclude>\n")
    # Shrines: a ===place=== per shrine under each Divine (UESP's game coordinates, or Dragonborn's
    # map's); Dragon Mounds: its Locations table.
    shrines_text = ("{|\n!Shrine\n|}\nintro\n=={{Anchor|Shrine of Akatosh}}==\nA shrine grants:\n"
                    "===Hilltop===\n[[File:x.jpg|thumb]]This shrine is atop a hill. It is old. It is grey.\n"
                    "'''Offerings''':\n*Bread\n{{Map Link|x=-84223|y=15343}}\n{{NewLeft}}\n"
                    "===Hilltop===\nIn [[Skyrim:Whiterun|Whiterun]].\n{{NewLine}}\n"
                    "=={{Anchor|Shrine of Auriel}}{{DG}}==\n===Isle===\nOn [[Skyrim:Solstheim|Solstheim]].\n"
                    "{{Map Link|map=Dragonborn|x=1|y=2}}\n==Notes==\nx\n")
    _uesp_page(src, "Skyrim:Shrines", shrines_text)
    _uesp_page(src, "Skyrim:Dragon Mounds", "intro\n==Locations==\n{|class=wikitable\n!Name\n|-\n"
               "|{{AL|C}}|'''{{Anchor|Rock Hill}}''' {{Map Link|x=-79774|y=78754|zoom=17}}\n|Hjaalmarch\n"
               "|{{Sort|3}}|Deserted\n|No\n|{{Sort|201}}|Opens during [[Skyrim:Diplomatic Immunity|Diplomatic Immunity]].\n"
               "|[[File:y.jpg|250px|thumb]]\n|}\n")
    # Inns: one row per line, cells split by ||; only the table above ===Other===. Stables: a list.
    _uesp_page(src, "Skyrim:Inns", "intro\n{| class=\"wikitable sortable\"\n!Region!!Name!!Location!!Innkeeper!!Services!!Details\n"
               "|-\n|[[SR:Whiterun Hold|Whiterun Hold]]||[[SR:Test Inn|Test Inn]]||[[SR:Riverwood|Riverwood]]||[[SR:Ann|Ann]]"
               "||Food, Lodging\n|-\n|[[Skyrim:Solstheim|Solstheim]]{{DB}}||[[Skyrim:Netch Inn|Netch Inn]]{{DB}}"
               "||West of [[Skyrim:Raven Rock|Raven Rock]]{{DB}}||[[Skyrim:Bo|Bo]]||Food||The only one.\n|}\n"
               "===Other===\n{|\n!x\n|-\n|[[SR:Tavern|Tavern]]||y\n|}\n")
    _uesp_page(src, "Skyrim:Stables", "intro\n:{{Place Link|Rock Camp}}\n")
    # Landmarks: a name may carry a stray left-to-right mark; "Halfway between..." gets no "In".
    _uesp_page(src, "Skyrim:Landmarks", "=== Landmarks ===\n:{{Place Link|Mid Summit\u200e}}\n")
    _uesp_page(src / "pages", "Skyrim:Mid Summit", "{{Place Summary\n|region=The Reach\n"
               "|location=Halfway between [[Skyrim:Markarth|Markarth]] and [[Skyrim:Falkreath|Falkreath]]\n}}")
    # Unique weapons and armour: a section per kind; a Creation Club item is left out, and one
    # another list already ticks from (the Krosis mask's form id) keeps no save.
    _uesp_page(src, "Skyrim:Unique Weapons", "intro\n==Bows==\n===[[Skyrim:Test Bow|Test Bow]]===\n{{Skyrim:Test Bow}}\n"
               "===[[Skyrim:Paid Bow|Paid Bow]] {{CC|Some Creation}}===\n{{Skyrim:Paid Bow}}\n")
    _uesp_page(src, "Skyrim:Unique Armor", "intro\n==Armor==\n===[[Skyrim:Twin Mask|Twin Mask]]===\n{{Skyrim:Twin Mask}}\n"
               "==Gallery==\n")
    _uesp_page(src / "pages", "Skyrim:Test Bow", "<noinclude>{{Trail|Items}}</noinclude>{{Artifact Summary\n"
               "|objectid=000abcde\n|enchant=''{{Nested|x}}''\n}}\n__NOTOC__[[Skyrim:Test Bow|Test Bow]] is a bow. "
               "It lies in [[Skyrim:Rock Camp|Rock Camp]]. It is fast. It is old.<includeonly>See more.</includeonly>\n\n==Notes==\n")
    _uesp_page(src / "pages", "Skyrim:Twin Mask", "{{Artifact Summary\n|objectid=00061cb9\n}}\nA mask.")
    _uesp_page(src, "Skyrim:Dragon Lairs", "intro\n<onlyinclude>\n:{{Place Link|Rock Camp}}\n</onlyinclude>")
    _uesp_page(src / "pages", "Skyrim:Rock Camp", "{{Place Summary\n|region=Whiterun Hold\n"
               "|location=West of [[Skyrim:Whiterun|Whiterun]]<br>North of a tower\n}}")
    # Crimson Nirnroot: a line per landmark, counts spelt out, a lead-in phrase, a long description.
    _uesp_page(src, "Skyrim:Crimson Nirnroot", "intro\n==Plants==\n44 plants:\n"
               "* [[Skyrim:Reeking Tower|Reeking Tower]]: 2 near the entrance, 1 outside top exit.\n"
               "* River: 2 before the fall (left and right). From the lower end of the stairway, 1 to the west and "
               "1 to the south (near camp)\n* Pumphouse: 1 between two falls to the west, accessible with "
               "[[Skyrim:Whirlwind Sprint|Whirlwind Sprint]] from the top\n==Notes==\n* 9 not a plant\n")
    # Dragon claws: the table on Quest Items, fields several to a line, an add-on claw.
    _uesp_page(src, "Skyrim:Quest Items", "intro\n==Dragon Claws==\n{| class=wikitable\n|-\n{{Item Data\n"
               " |name=Amethyst Claw, Left Half\n |displayname=Amethyst Claw, Left Half {{DB}}\n"
               " |id=xx01cac0|weight=0.5|value=200\n |quest=Lost Legacy\n}}\n{{Item Data\n |name=Iron Claw\n"
               " |id=0008cdfa|weight=0.5|value=75\n |quest=Evil in Waiting\n |notes=* Located in "
               "[[Skyrim:Valthume Catacombs|Valthume Catacombs]] ([[Skyrim:The Reach|The Reach]])\n"
               "* Combination: '''Dragon&mdash;Hawk&mdash;Wolf'''}}\n|}\n==Other==\n{{Item Data\n |name=Not a claw\n}}\n")
    # Shadowmarks: a city with UESP's map marks (one entry marked twice), one off its map, a
    # Creation Club one left out; then the table of other places, an add-on's renamed.
    _uesp_page(src, "Skyrim:Shadowmarks (Thieves Guild)",
               "intro\n== Marks ==\n*{{Shadowmark|Guild}}: legend\n\n== Whiterun ==\n{{Perk Tree\n|perks=\n"
               "{{Image Mark|100|200|1|mark_alt=A||position=on}}\n{{Image Mark|300|200|2|mark_alt=B}}\n"
               "{{Image Mark|200|400|3|mark_alt=B}}\n}}\n*{{Shadowmark|Danger}}\n\n"
               ":1. [[Skyrim:Amren's House|Amren's House]], on the left of the door.\n\n*{{Shadowmark|Guild}}\n"
               ":2./3. [[SR:Riftweald Manor|Riftweald Manor]]&mdash;one by the door, another by the back.\n"
               "===Not on map===\n*{{Shadowmark|Safe}}\n**At the left, gated end of the stream.\n"
               "** [[Skyrim:Sanctum|Sanctum]]{{CC|Shadowfoot Sanctum}}, on a banner.\n"
               "==Other Places==\n{| class=wikitable\n|-\n|rowspan=2|[[Skyrim:Raven Rock|{{Anchor|Raven Rock}}]]{{DB}}"
               "||{{Shadowmark|Guild}}||\n* Left of [[Skyrim:Glover's House|Glover's House]].\n|-\n"
               "|{{Shadowmark|Loot}}||\n* Barrel in the basement; a cache.\n|-\n"
               "|[[Skyrim:Silverdrift Lair|{{Anchor|Silverdrift Lair}}]]||{{Shadowmark|Loot}}||\n* Two above it.{{CC|x}}\n"
               "|}\n\n== Bugs ==\n{{Bug|x}}\n")
    # Black Books: the compilation names each book's page; an add-on's form ids take its slot.
    _uesp_page(src, "Skyrim:Black Book (book)", "{{Mod Header|Dragonborn}}{{Game Book Compilation\n|mod=x\n"
               "|lorename=Black Book\n|Waking Dreams|Black Book: Waking Dreams (book)|\n}}")
    _uesp_page(src / "pages", "Skyrim:Black Book: Waking Dreams (book)",
               "{{Mod Header|Dragonborn}}{{Game Book\n|id=xx016e22\n|quest=[[Skyrim:Untold (quest)|Untold (quest)]]\n"
               "|loc=*The [[Skyrim:Temple of Miraak|Temple of Miraak]]\n}}")
    # Elder Scrolls: a section each, an add-on's id taking its slot, the quest it comes with.
    _uesp_page(src, "Skyrim:Elder Scroll",
               "intro\n==Elder Scroll (Dragon)==\nFound in a tower. It can be sold.\n\n{|\n{{Item Data\n |name=Elder Scroll\n"
               " |id=0002d513|weight=20\n}}\n|}\n\n==Elder Scroll (Sun)==\nThis scroll is added by the Dawnguard add-on. "
               "It is carried by [[Skyrim:Serana|Serana]] (see [[#Notes|notes]]).\n\n{|\n{{Item Data\n |name=Elder Scroll (Sun)\n"
               " |displayname=Elder Scroll (Sun) {{DG}}\n |id=xx011A13|weight=20\n}}\n|}\n\n==Notes==\n* x\n")
    # Houses: a section per kind (Creation Club ones left out); a city house's price and housecarl
    # come from the table, and a note keeps the sentences on how to get the house.
    _uesp_page(src, "Skyrim:Houses",
               "intro\n== City Houses ==\n{| class=\"wikitable\"\n!Location!!Name!!Housecarl!!Value\n|-\n"
               "|style=\"text-align: left;\"|[[Skyrim:Whiterun|Whiterun]]||style=\"text-align: left;\"|"
               "[[Skyrim:Breezehome|Breezehome]]||[[Skyrim:Lydia|Lydia]]||5,000||x\n|}\n\n===Breezehome===\n"
               "{| class=\"vtop\"\n| [[File:a.jpg|right|thumb|In [[Skyrim:Whiterun|Whiterun]]]]Breezehome is in "
               "Whiterun. It is small.\n|}\n==Hearthfire Houses{{HF}}==\nPlots.\n\n===Lakeview Manor===\n"
               "{| class=\"vtop\"\n| {{{style1}}} | [[File:b.jpg|thumb|A [[Skyrim:Armory|armory]] wing]]\n"
               "South of a lake lies the plot. It has a view. The land can be purchased from the steward.\n|-\n"
               "| {{Skyrim:Lakeview Manor}}\n|}\n==Creation Club Houses{{CC}}==\n===Myrwatch===\nA tower.\n"
               "== Notes ==\n* x\n")
    # Lost to the Ages: a shard's note is its section's first sentence when that says where, and the
    # first sentence naming the shard that doesn't lean on "it"; the forge lists what can be forged.
    _uesp_page(src, "Skyrim:Lost to the Ages",
               "{{Quest Header\n|Reward=[[Skyrim:Zephyr|Zephyr]] (optional), <br>[[Skyrim:Aetherial Crown|Aetherial Crown]], "
               "or<br> [[Skyrim:Aetherial Staff|Aetherial Staff]]\n|ID=DLC1LD\n}}\n==Detailed Walkthrough==\n"
               "===The Tonal Lock===\nSolve it. Behind the lock is the [[Skyrim:Aetherium Shard|Aetherium Shard]].\n"
               "====The Aetherium Site====\n'''''A note.'''''\n\nThis is located north of a bridge. The Aetherium Shard "
               "is on a podium.\n====The Aetherium Mine====\nThe shard here is in [[Skyrim:Raldbthar|Raldbthar]].\n"
               "====The Aetherium Storage====\n[[File:x.jpg]]\nA building sits south of Mzulft. Pick it and take the "
               "Aetherium Shard.\n===The Aetherium Forge===\nForge.\n")
    # Treasure maps: the table (a title on its own line, a chest with two Map Links, an add-on map
    # whose page gives no place), each map's page with where it is and UESP's directions.
    _uesp_page(src, "Skyrim:Treasure Maps",
               "intro\n{| class=\"wikitable\"\n! ID !! Title !! Map !! Chest\n|-\n|{{ID|000EF07A}}\n|\n"
               "[[Skyrim:Treasure Map I|Treasure Map I]]\n|\n{{Show Named Value|Skyrim:Treasure Map I|loc}}\n"
               "|[[Skyrim:Dragon Bridge|Dragon Bridge]] (map: {{Map Link|C|chest}}, {{Map Link|K|key}})\n|-\n"
               "|{{ID|xx02BAAE}}\n|[[Skyrim:Deathbrand Treasure Map|Deathbrand Treasure Map]] {{DB}}\n"
               "|[[Skyrim:Haknir's Shoal|Haknir's Shoal]] {{DB}} {{Map Link|H}}\n|[[Skyrim:Solstheim|Solstheim]] {{DB}}\n|}\n")
    _uesp_page(src / "pages", "Skyrim:Treasure Map I",
               "{{Game Book\n|id=000EF07A\n|loc=*Unmarked camp south of the [[Skyrim:Guardian Stones|Guardian Stones]]\n"
               "}}\n==Explicit Instructions==\n*Face the bridge.\n**A side note.\n*Dig by the stump\n==Bugs==\n*x\n")
    _uesp_page(src / "pages", "Skyrim:Deathbrand Treasure Map", "Quest items are objects.")
    # Achievements: the base game's table (with a Group column and a Platinum row), then an add-on's.
    base = "".join(f"|-\n| [[File:a.png|46px]]\n| 10 || {{{{Sort|0}}}}|Bronze\n| General\n| [[Skyrim:Ach {n}|Ach {n}]]\n"
                   f"| Reach level {n}\n" for n in range(2, 74))
    _uesp_page(src, "Skyrim:Achievements",
               "intro\n{|class=wikitable\n!Points\n!Group\n!Name\n!Description\n"
               "|-\n| [[File:a.png|46px]]\n| 10\n| [[Skyrim:Main Quest|Main Quest]]\n"
               "| [[Skyrim:Unbound (achievement)|Unbound]]\n| Complete [[Skyrim:Unbound|Unbound]]\n"
               + base + "|-\n| [[File:p.png]]\n| N/A\n| General\n| {{Anchor|Platinum Trophy}}\n| All trophies\n|}\n\n"
               "== [[Skyrim:Dragonborn|Dragonborn]] ==\n\n{|class=wikitable\n!Name\n!Description\n"
               "|-\n| [[File:o.png]]\n| 20\n| [[Skyrim:Outlander|Outlander]]\n| Arrive on Solstheim\n"
               "|-\n| [[File:t.png]]\n| 20\n| [[Skyrim:Two Ends (achievement)|Two Ends]]\n"
               "| Complete [[Skyrim:Two Ends|Two Ends]] and more\n|}\n")
    # Daedric quests: the reward column names artifacts and other rewards; an artifact that is a
    # book also counts once read, and one that is handed back counts once its quest is done.
    _uesp_page(src, "Skyrim:Daedric Quests", "{|\n! Quest !! Prince !! Level !! colspan=2| Reward\n! Where\n"
               "|-\n| [[Skyrim: Gift|Gift]] || [[lore:Azura|Azura]] || 5\n|{{AL|C}}| [[File:a.png|48px]]\n"
               "| [[Skyrim:Star Book|Star Book]] or [[Skyrim:Plain Axe|Plain Axe]]\n| A shrine\n|-\n"
               "| [[Skyrim:Two Ends|Two Ends]] (part of [[Skyrim:Main Quest|the main quest]]) || y || 1\n|{{AL|C}}|\n"
               "| [[Skyrim:Skeleton Key|Skeleton Key]], then [[Skyrim:Gold|gold]]\n|\n|}")
    artifact = "{{Artifact Summary\n|artifacttype=Daedric Artifact\n|objectid=0001a332\n}}\n"
    _uesp_page(src / "pages", "Skyrim:Star Book", artifact + "{{Game Book\n|id=0001A332\n}}")
    _uesp_page(src / "pages", "Skyrim:Skeleton Key", artifact.replace("0001a332", "0003a070 \t"))
    _uesp_page(src / "pages", "Skyrim:Plain Axe", "{{Weapon Summary\n|objectid=00012345\n}}")
    _uesp_page(src / "pages", "Skyrim:Gold", "Coins.")
    _uesp_page(src, "Skyrim:Main Quest", "==Quests==\n* {{Quest Link|Unbound}}\n* {{Quest Link|Two Ends}}\n"
               "==Radiant Quests==\n* {{Quest Link|Not Me}}\n")
    _uesp_page(src, "Skyrim:Side Quests", "==Whiterun==\n{{Quest Link|Unbound}} {{Quest Link|Siege}}\n"
               "==Other==\n{{Quest Link|Plain}}\n==Dungeons==\n{{Quest Link|Gift}}\n==Other==\n{{Quest Link|Siege Two}}\n")
    header = "{{{{Quest Header\n|ID={}\n|description=Escape [[Skyrim:Helgen|Helgen]].\n}}}}\n"
    _uesp_page(src / "pages", "Skyrim:Unbound", header.format("MQ101") +
               "{{Journal Entries\n|150||text {{Quest Objective|30|Go}}\n|900|fin|Free.\n|missing=0\n}}")
    _uesp_page(src / "pages", "Skyrim:Two Ends", header.format("MQ201<br>MQ201Misc") +
               "{{Journal Entries\n|id=MQ201Misc\n|10|fin|x\n|!|Two Ends|MQ201\n|160:3|fin|a\n|^|fin|b\n"
               "|170|fin|c\n}}")
    _uesp_page(src / "pages", "Skyrim:Siege", header.format("CWSiege") + "{{Journal Entries\n|9000|fin|x\n}}")
    _uesp_page(src / "pages", "Skyrim:Siege Two", header.format("CWSiege") + "{{Journal Entries\n|9000|fin|x\n}}")
    _uesp_page(src / "pages", "Skyrim:Gift", header.format("DA01") + "{{Journal Entries\n|200|fin|x\n}}")
    _uesp_page(src / "pages", "Skyrim:Plain", header.format("Plain") + "{{Journal Entries\n|10||x\n}}")

    tool.main([str(src), str(tmp_path / "packs")])
    out = tmp_path / "packs" / "skyrim" / "main" / "checklists"
    ach = yaml.safe_load((out / "achievements.yaml").read_text())["sections"]
    # The n-th row is Steam's NEW_ACHIEVEMENT_<n>_0; ids are the API names slugged, as the Steam
    # importer makes them. Completing a quest implies its entry; anything more doesn't.
    assert [(s["name"], len(s["items"])) for s in ach] == [("Main Quest", 1), ("General", 72), ("Dragonborn", 2)]
    assert ach[0]["items"][0] == {"id": "new-achievement-1-0", "name": "Unbound", "steam": "NEW_ACHIEVEMENT_1_0",
                                  "notes": "Complete Unbound", "implies": ["check:quests-main-quest/unbound"]}
    assert ach[2]["items"] == [
        {"id": "new-achievement-74-0", "name": "Outlander", "steam": "NEW_ACHIEVEMENT_74_0", "notes": "Arrive on Solstheim"},
        {"id": "new-achievement-75-0", "name": "Two Ends", "steam": "NEW_ACHIEVEMENT_75_0",
         "notes": "Complete Two Ends and more"}]
    walls = yaml.safe_load((out / "word-walls.yaml").read_text())
    assert walls["markers"] == "word_walls"
    # Sections are holds in their order; a word the Greybeards, Paarthurnax or a quest scene teaches
    # isn't a wall.
    assert [(s["name"], [i["id"] for i in s["items"]]) for s in walls["sections"]] == [
        ("The Pale", ["high-gate-ruins"]), ("The Rift", ["forelhost"])]
    assert walls["sections"][1]["items"][0]["notes"] == "Storm Call, word 1 (STRUN). Southeast of Riften; West of a beacon."
    assert walls["sections"][0]["items"][0]["notes"] == "Storm Call, word 2 (Bah). Opens with a quest."
    ruins = yaml.safe_load((out / "dwarven-ruins.yaml").read_text())
    assert ruins["markers"] == "dwarven_ruins"
    assert [(s["name"], [i["id"] for i in s["items"]]) for s in ruins["sections"]] == [
        ("Winterhold", ["alftand"]), ("Solstheim", ["nchardak"]), ("Other realms", ["blackreach"])]
    assert ruins["sections"][0]["items"][0]["notes"] == "Southwest of Winterhold."
    assert ruins["sections"][2]["items"][0]["notes"] == "Beneath Alftand. Within it: Debate Hall."
    for name, section, item, notes in [
            ("orc-strongholds", "The Reach", "plainhold", "An Orc stronghold southeast of Markarth."),
            ("giant-camps", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower."),
            ("dragon-lairs", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower."),
            ("nordic-ruins", "Whiterun Hold", "rock-barrow", "West of Whiterun; North of a tower."),
            ("forts", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower."),
            ("mines", "Eastmarch", "town-mine", "In Darkwater Crossing."),
            ("military-camps", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower."),
            ("ships", "Whiterun Hold", "rock-barrow", "West of Whiterun; North of a tower."),
            ("daedric-shrines", "The Rift", "grove-shrine", "Only accessible through Test Cave."),
            ("towers", "The Reach", "stone-tower", "West of Markarth; East of a hill."),
            ("camps", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower."),
            ("caves", "Eastmarch", "town-mine", "In Darkwater Crossing."),
            ("landmarks", "The Reach", "mid-summit", "Halfway between Markarth and Falkreath."),
            ("stables", "Whiterun Hold", "rock-camp", "West of Whiterun; North of a tower.")]:
        places = yaml.safe_load((out / f"{name}.yaml").read_text())
        assert places["markers"] == name.replace("-", "_") and places["group"] == "Places"
        assert [(s["name"], [(i["id"], i["notes"]) for i in s["items"]]) for s in places["sections"]] == [
            (section, [(item, notes)])]
    shrines = yaml.safe_load((out / "shrines.yaml").read_text())
    assert shrines["markers"] == "divine_shrines"
    assert [(s["name"], [(i["id"], i["notes"]) for i in s["items"]]) for s in shrines["sections"]] == [
        ("Akatosh", [("akatosh-hilltop", "This shrine is atop a hill. It is old."), ("akatosh-hilltop-2", "In Whiterun.")]),
        ("Auriel", [("auriel-isle", "On Solstheim.")])]
    assert [e.get("game") or e.get("solstheim") for e in tool.shrine_entries(shrines_text)] == [
        (-84223, 15343), None, (1, 2)]
    mounds = yaml.safe_load((out / "dragon-mounds.yaml").read_text())
    assert mounds["markers"] == "dragon_mounds" and mounds["sections"] == [
        {"id": "hjaalmarch", "name": "Hjaalmarch", "items": [{
            "id": "rock-hill", "name": "Dragon mound (Rock Hill)", "notes": "Opens during Diplomatic Immunity.",
            "links": ["https://en.uesp.net/wiki/Skyrim:Dragon_Mounds#Rock_Hill"]}]}]
    inns = yaml.safe_load((out / "inns.yaml").read_text())
    assert inns["markers"] == "inns" and inns["sections"] == [
        {"id": "whiterun-hold", "name": "Whiterun Hold", "items": [{
            "id": "test-inn", "name": "Test Inn", "notes": "In Riverwood. Innkeeper: Ann.",
            "links": ["https://en.uesp.net/wiki/Skyrim:Test_Inn"]}]},
        {"id": "solstheim", "name": "Solstheim", "items": [{
            "id": "netch-inn", "name": "Netch Inn", "notes": "West of Raven Rock. Innkeeper: Bo. The only one.",
            "links": ["https://en.uesp.net/wiki/Skyrim:Netch_Inn"]}]}]
    settlements = yaml.safe_load((out / "settlements.yaml").read_text())
    assert settlements["markers"] == "settlements"
    assert [(s["name"], [i["id"] for i in s["items"]]) for s in settlements["sections"]] == [
        ("Whiterun Hold", ["rock-camp"]), ("Eastmarch", ["town-mine"])]
    docks = yaml.safe_load((out / "docks-and-lighthouses.yaml").read_text())
    assert docks["markers"] == "docks"
    assert [(s["name"], [i["id"] for i in s["items"]]) for s in docks["sections"]] == [
        ("Whiterun Hold", ["rock-camp"]), ("Eastmarch", ["town-mine"])]
    unique = yaml.safe_load((out / "unique-weapons-and-armour.yaml").read_text())
    assert unique["markers"] == "unique_items"
    assert unique["sections"] == [
        {"id": "bows", "name": "Bows", "items": [{
            "id": "test-bow", "name": "Test Bow", "notes": "Test Bow is a bow. It lies in Rock Camp. It is fast.",
            "links": ["https://en.uesp.net/wiki/Skyrim:Test_Bow"], "save": "has:000ABCDE"}]},
        {"id": "armor", "name": "Armor", "items": [{
            "id": "twin-mask", "name": "Twin Mask", "notes": "A mask.", "links": ["https://en.uesp.net/wiki/Skyrim:Twin_Mask"]}]}]
    claws = yaml.safe_load((out / "dragon-claws.yaml").read_text())
    assert claws["markers"] == "dragon_claws"
    assert claws["sections"][0]["items"] == [
        {"id": "amethyst-claw-left-half", "name": "Amethyst Claw, Left Half", "notes": "Quest: Lost Legacy.",
         "links": ["https://en.uesp.net/wiki/Skyrim:Quest_Items#Dragon_Claws"], "save": "has:0401CAC0"},
        {"id": "iron-claw", "name": "Iron Claw",
         "notes": "Located in Valthume Catacombs (The Reach). Door combination: Dragon, Hawk, Wolf. Quest: Evil in Waiting.",
         "links": ["https://en.uesp.net/wiki/Skyrim:Quest_Items#Dragon_Claws"], "save": "has:0008CDFA"}]
    artifacts = yaml.safe_load((out / "daedric-artifacts.yaml").read_text())
    assert artifacts["markers"] == "daedric_artifacts" and artifacts["group"] == "Collectibles"
    assert artifacts["sections"][0]["items"] == [
        {"id": "star-book", "name": "Star Book", "notes": "Azura's reward for Gift, from level 5. Reward: Star Book or Plain Axe.",
         "links": ["https://en.uesp.net/wiki/Skyrim:Star_Book"], "save": "has:0001A332|read:0001A332"},
        {"id": "skeleton-key", "name": "Skeleton Key",
         "notes": "y's reward for Two Ends, from level 1. Reward: Skeleton Key, then gold.",
         "links": ["https://en.uesp.net/wiki/Skyrim:Skeleton_Key"], "save": "has:0003A070|quest:TG08B:200"}]
    maps = yaml.safe_load((out / "treasure-maps.yaml").read_text())
    assert maps["markers"] == "treasure_maps" and "save" not in maps["sections"][0]["items"][0]
    assert [(s["name"], [(i["id"], i["notes"]) for i in s["items"]]) for s in maps["sections"]] == [
        ("Skyrim", [("treasure-map-i", "Map: Unmarked camp south of the Guardian Stones. Chest: Dragon Bridge. "
                                       "Face the bridge. Dig by the stump.")]),
        ("Dragonborn", [("deathbrand-treasure-map", "Map: Haknir's Shoal. Chest: Solstheim.")])]
    homes = yaml.safe_load((out / "houses.yaml").read_text())
    assert homes["markers"] == "houses" and homes["group"] == "Places"
    assert [(s["name"], [(i["id"], i["notes"]) for i in s["items"]]) for s in homes["sections"]] == [
        ("City houses", [("breezehome", "Breezehome is in Whiterun. Price: 5,000 gold. Housecarl: Lydia.")]),
        ("Hearthfire", [("lakeview-manor", "South of a lake lies the plot. "
                                           "The land can be purchased from the steward.")])]
    shards = yaml.safe_load((out / "aetherium.yaml").read_text())
    assert shards["markers"] == "aetherium"
    assert [(i["id"], i["notes"], i.get("save")) for i in shards["sections"][0]["items"]] == [
        ("arkngthamz-shard", "Behind the lock is the Aetherium Shard. Part of Lost to the Ages.", "quest:DLC1LD:126"),
        ("deep-folk-crossing-shard", "This is located north of a bridge. The Aetherium Shard is on a podium. "
                                     "Part of Lost to the Ages.", None),
        ("raldbthar-shard", "The shard here is in Raldbthar. Part of Lost to the Ages.", None),
        ("dwarven-storeroom-shard", "A building sits south of Mzulft. Part of Lost to the Ages.", None),
        ("aetherium-forge", "In the Ruins of Bthalft, opened by the four shards. Forge one of: Aetherial Crown, "
                            "Aetherial Staff.", "quest:DLC1LD:225")]
    assert shards["sections"][0]["items"][-1]["implies"] == [
        "check:aetherium/arkngthamz-shard", "check:aetherium/deep-folk-crossing-shard",
        "check:aetherium/raldbthar-shard", "check:aetherium/dwarven-storeroom-shard"]
    scrolls = yaml.safe_load((out / "elder-scrolls.yaml").read_text())
    assert scrolls["markers"] == "elder_scrolls"
    assert [(s["name"], [(i["id"], i["notes"], i["save"]) for i in s["items"]]) for s in scrolls["sections"]] == [
        ("Skyrim", [("elder-scroll-dragon", "Found in a tower. It can be sold.", "has:0002D513|quest:DA04:100")]),
        ("Dawnguard", [("elder-scroll-sun", "The scroll is carried by Serana.", "has:02011A13|quest:DLC1VQ01:200")])]
    black = yaml.safe_load((out / "black-books.yaml").read_text())
    assert black["markers"] == "black_books" and black["group"] == "Books"
    assert black["sections"][0]["items"] == [
        {"id": "waking-dreams", "name": "Black Book: Waking Dreams", "notes": "The Temple of Miraak. Quest: Untold.",
         "links": ["https://en.uesp.net/wiki/Skyrim:Black_Book:_Waking_Dreams_(book)"],
         "save": "has:04016E22|read:04016E22"}]
    marks = yaml.safe_load((out / "shadowmarks.yaml").read_text())
    assert marks["markers"] == "shadowmarks" and marks["group"] == "Places"
    assert [(s["name"], [(i["id"], i["name"]) for i in s["items"]]) for s in marks["sections"]] == [
        ("Whiterun", [("danger-amrens-house", "Danger: Amren's House"), ("guild-riftweald-manor", "Guild: Riftweald Manor"),
                      ("safe-at-the-left-gated-end-of-the-stream", "Safe: At the left, gated end of the stream")]),
        ("Raven Rock (Dragonborn)", [("guild-left-of-glovers-house", "Guild: Left of Glover's House"),
                                     ("loot-barrel-in-the-basement", "Loot: Barrel in the basement")])]
    assert marks["sections"][0]["items"][1]["notes"] == "Riftweald Manor—one by the door, another by the back."
    assert marks["sections"][1]["items"][0]["links"] == [
        "https://en.uesp.net/wiki/Skyrim:Shadowmarks_(Thieves_Guild)#Raven_Rock"]
    assert not any("save" in i for s in marks["sections"] for i in s["items"])
    crimson = yaml.safe_load((out / "crimson-nirnroot.yaml").read_text())
    assert [(s["name"], [i["name"] for i in s["items"]]) for s in crimson["sections"]] == [
        ("Reeking Tower", ["Near the entrance (1 of 2)", "Near the entrance (2 of 2)", "Outside top exit"]),
        ("River", ["Before the fall (left)", "Before the fall (right)", "From the lower end of the stairway: to the west",
                   "From the lower end of the stairway: to the south (near camp)"]),
        ("Pumphouse", ["Between two falls to the west"])]
    assert crimson["sections"][2]["items"][0]["notes"] == "Accessible with Whirlwind Sprint from the top."
    assert crimson["sections"][0]["items"][0]["id"] == "reeking-tower-1" and "markers" not in crimson
    standing = yaml.safe_load((out / "standing-stones.yaml").read_text())["sections"]
    assert [len(s["items"]) for s in standing] == [13, 1]
    assert standing[0]["items"][0] == {"id": "the-0-stone", "name": "The 0 Stone",
                                       "notes": "Near place 0. Visible from afar.",
                                       "links": ["https://en.uesp.net/wiki/Skyrim:The_0_Stone"]}
    assert standing[1]["items"][0]["notes"] == "West of Thirsk Mead Hall"
    main = yaml.safe_load((out / "quests-main-quest.yaml").read_text())
    assert main["group"] == "Quests"
    assert main["markers"] == "quests_main_quest"
    unbound, two_ends = main["sections"][0]["items"]
    assert unbound == {"id": "unbound", "name": "Unbound", "notes": "Escape Helgen.",
                       "links": ["https://en.uesp.net/wiki/Skyrim:Unbound"], "save": "quest:MQ101:900"}
    assert two_ends["save"] == "quest:MQ201:160|MQ201:170"  # the header's first id, its own table
    daedric = yaml.safe_load((out / "quests-daedric-quests.yaml").read_text())["sections"]
    assert [i["id"] for i in daedric[0]["items"]] == ["gift"]  # a quest line's own quests are left there
    side = yaml.safe_load((out / "quests-side-quests.yaml").read_text())["sections"]
    # Unbound is the main quest's; the two sieges are one quest in the game, so neither is linked;
    # a quest with no finishing stage isn't either. Sections keep unique ids.
    assert [(s["id"], [i["id"] for i in s["items"]]) for s in side] == [
        ("whiterun", ["siege"]), ("other", ["plain"]), ("other-2", ["siege-two"])]
    assert not any("save" in i for s in side for i in s["items"])
    books = yaml.safe_load((out / "skill-books.yaml").read_text())
    assert [s["name"] for s in books["sections"]] == ["Alchemy", "Alteration"]
    warrior = books["sections"][1]["items"][0]
    assert warrior["id"] == "warrior" and warrior["name"] == "Warrior"
    assert warrior["notes"] == "Copies: The Hall (Whiterun), on a shelf; Cave (Dragonborn)"
    assert warrior["links"] == ["https://en.uesp.net/wiki/Skyrim:Warrior_(book)"]
    assert books["markers"] == "skill_books"
    assert books["sections"][0]["items"][0]["notes"] == warrior["notes"]
    # The pins tool puts a pin on each copy it can place: here the one with game coordinates.
    spec = importlib.util.spec_from_file_location("skyrim_pins", REPO_PACKS.parent / "tools" / "skyrim_pins.py")
    pins_tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pins_tool)
    pins, copies, pinned = pins_tool.book_pins(src)
    assert (copies, pinned) == (4, 2)
    assert [(p["id"], p["item"], p["notes"]) for p in pins] == [
        ("sithis-1", "sithis", "The Hall (Whiterun), on a shelf"), ("warrior-1", "warrior", "The Hall (Whiterun), on a shelf")]
    assert pins[0]["pos"] == [-round(pins_tool.game_to_map(1, 2)[1], 1), round(pins_tool.game_to_map(1, 2)[0], 1)]
    # Shadowmarks keep their city-map layout around the crest; the rest fan out beyond it.
    mark_pins = pins_tool.mark_pins(src, out / "shadowmarks.yaml")
    wx, wy = pins_tool.CITY["Whiterun"]
    scale = pins_tool.MARK_SCALE
    assert [(p["id"], p.get("item"), p.get("map")) for p in mark_pins] == [
        ("danger-amrens-house", None, None), ("guild-riftweald-manor", None, None),
        ("guild-riftweald-manor-mark-2", "guild-riftweald-manor", None),
        ("safe-at-the-left-gated-end-of-the-stream", None, None),
        ("guild-left-of-glovers-house", None, "solstheim"), ("loot-barrel-in-the-basement", None, "solstheim")]
    assert mark_pins[0]["pos"] == [-round(wy - 200 / 3 * scale, 1), round(wx - 100 * scale, 1)]  # mean (200, 266.7)
    reach = max(math.hypot(p["pos"][1] - wx, -p["pos"][0] - wy) for p in mark_pins[:3])
    assert math.hypot(mark_pins[3]["pos"][1] - wx, -mark_pins[3]["pos"][0] - wy) > reach
    masks = yaml.safe_load((out / "dragon-priest-masks.yaml").read_text())
    assert [[i["id"] for i in s["items"]] for s in masks["sections"]] == [["krosis"], ["dukaan"]]
    assert masks["sections"][0]["items"][0]["notes"] == "Krosis is a mask found upon Shearpoint."
    stones = yaml.safe_load((out / "stones-of-barenziah.yaml").read_text())["sections"][0]["items"]
    assert len(stones) == 24 and stones[0]["name"] == "Place 0"
    assert stones[0]["notes"] == ("Riften: Place 0, on a table. Marked as stolen unless your faction rank "
                                  "allows it. Related quest: A Quest.")
    assert "CC BY-SA 2.5" in (out / "stones-of-barenziah.yaml").read_text()


def test_skyrim_pack_has_the_collectibles():
    game = load_game(REPO_PACKS / "skyrim")
    items = game.modes["main"].checklist_items()
    assert len(items) == 90 + 14 + 24 + 258 + 54 + 19 + 75 + 22 + 44 + 12 + 18 + 104 + 7 + 3 + 13 + 5 + 9 + 4 + 12 + 11 + 46 + 32 + 26 + 19 + 15 + 6 + 91 + 10 + 20 + 10 + 92 + 40 + 72 + 61 + 24 + 18 + 6
    assert game.platforms["steam"]["app_id"] == 489830
    assert list(game.maps) == ["skyrim", "solstheim"]  # the mainland, then the Dragonborn island
    assets = REPO_PACKS / "skyrim" / "assets"
    for m in game.maps.values():
        assert m.kind == "image" and (assets / m.url).is_file()
        (sharp,) = m.styles
        assert sharp["default"] and sharp["max_zoom"] == 1
        for z in (0, 1):  # the tile in each zoom's top-left corner
            assert (assets / sharp["url"].format(z=z, x=0, y=0)).is_file()
    # Approximate pins: every mask (the 4 Dragonborn ones on Solstheim) and every stone, each its
    # checklist entry.
    mode = game.modes["main"]
    on_solstheim = {m.id for m in mode.markers.values() if m.map == "solstheim"}
    assert {"ahzidal", "dukaan", "miraak", "zahkriisos", "benkongerike", "wind-stone", "waking-dreams"} <= on_solstheim
    # Every word wall but the two in other realms (Apocrypha, the Forgotten Vale), and every
    # Standing Stone and All-Maker Stone.
    for checklist, category, pinned in [("dragon-priest-masks", "dragon_priest_masks", 14),
                                        ("stones-of-barenziah", "stones_of_barenziah", 24),
                                        ("word-walls", "word_walls", 52),
                                        ("standing-stones", "standing_stones", 19),
                                        ("dwarven-ruins", "dwarven_ruins", 21),
                                        ("dragon-claws", "dragon_claws", 12),
                                        ("daedric-artifacts", "daedric_artifacts", 18),
                                        ("black-books", "black_books", 7),
                                        ("elder-scrolls", "elder_scrolls", 3),
                                        ("aetherium", "aetherium", 5),
                                        ("houses", "houses", 9),
                                        ("orc-strongholds", "orc_strongholds", 4),
                                        ("giant-camps", "giant_camps", 12),
                                        ("dragon-lairs", "dragon_lairs", 11),
                                        ("nordic-ruins", "nordic_ruins", 46),
                                        ("forts", "forts", 32),
                                        ("mines", "mines", 26),
                                        ("military-camps", "military_camps", 19),
                                        ("ships", "ships", 15),
                                        ("docks-and-lighthouses", "docks", 6),
                                        ("daedric-shrines", "daedric_shrines", 10),
                                        ("towers", "towers", 20),
                                        ("camps", "camps", 10),
                                        ("caves", "caves", 91),
                                        ("landmarks", "landmarks", 40),
                                        ("settlements", "settlements", 71),
                                        ("shrines", "divine_shrines", 60),
                                        ("dragon-mounds", "dragon_mounds", 24),
                                        ("inns", "inns", 18),
                                        ("stables", "stables", 6),
                                        ("treasure-maps", "treasure_maps", 13),
                                        ("unique-weapons-and-armour", "unique_items", 84)]:
        pins = [m for m in mode.markers.values() if m.category == category]
        assert len(pins) == pinned and mode.checklists[checklist].markers == category
        entries = {i.id for i in mode.checklist_items().values() if i.checklist == checklist}
        assert {m.id for m in pins} <= entries
    # Skill books: a pin per copy that can be placed, each naming its book; any copy ticks the book.
    books = [m for m in mode.markers.values() if m.category == "skill_books"]
    assert len(books) == 311 and mode.checklists["skill-books"].markers == "skill_books"
    # Shadowmarks: a pin per mark around its city's crest; Riftweald Manor's two marks are one entry.
    marks = [m for m in mode.markers.values() if m.category == "shadowmarks"]
    assert len(marks) == 105 and mode.checklists["shadowmarks"].markers == "shadowmarks"
    assert [m.id for m in marks if m.item] == ["guild-riftweald-manor-mark-2"]
    assert {m.item or m.id for m in marks} == {i.id for i in items.values() if i.checklist == "shadowmarks"}
    assert {m.id for m in marks if m.map == "solstheim"} == {
        i.id for i in items.values() if i.checklist == "shadowmarks" and i.section == "raven-rock"}
    # Quest starts: each quest line's checklist owns a category of pins where its quests are picked
    # up. The ten that start anywhere or off the map (Sovngarde, the Soul Cairn, Apocrypha) have none.
    starts = [m for m in mode.markers.values() if m.category.startswith("quests_")]
    assert len(starts) == 248
    for m in starts:
        checklist = mode.checklists[m.category.replace("_", "-")]
        assert checklist.markers == m.category and not mode.categories[m.category].tracked
        assert f"check:{checklist.id}/{m.id}" in items and m.notes.startswith("Starts at ")
    assert {m.id for m in starts if m.map == "solstheim"} >= {"a-new-debt", "azras-staffs"}
    # Nirnroot regrows: UESP's 19 named clusters are a map layer, not counted.
    nirnroot = [m for m in mode.markers.values() if m.category == "nirnroot"]
    assert len(nirnroot) == 19 and not mode.categories["nirnroot"].tracked
    assert not any(l.markers == "nirnroot" for l in mode.checklists.values())
    # Stalhrim deposits regrow too: UESP's 7 places (19 deposits), all on Solstheim, not counted.
    stalhrim = [m for m in mode.markers.values() if m.category == "stalhrim"]
    assert len(stalhrim) == 7 and not mode.categories["stalhrim"].tracked
    assert {m.map for m in stalhrim} == {"solstheim"}
    assert sum(int(re.match(r"Stalhrim \((\d+)\)", m.name).group(1)) for m in stalhrim) == 19
    assert len({m.item for m in books}) == 90 and all(m.id.startswith(m.item + "-") for m in books)
    assert game.platforms["save"] == {"format": "skyrim"}
    # Steam achievements: Special Edition's API names, in the game's order; quest ones imply the quest.
    ach = [i for i in items.values() if i.checklist == "achievements"]
    assert [i.steam for i in ach] == [f"NEW_ACHIEVEMENT_{n}_0" for n in range(1, 76)]
    assert ach[0].name == "Unbound" and ach[0].implies == ["check:quests-main-quest/unbound"]
    assert ach[74].name == "Solstheim Explorer" and sum(1 for i in ach if i.implies) == 21
    places = [i for i in items.values() if i.checklist in ("word-walls", "standing-stones", "dwarven-ruins",
                                                                     "crimson-nirnroot", "shadowmarks", "treasure-maps", "houses",
                                                                     "orc-strongholds", "giant-camps", "dragon-lairs",
                                                                     "nordic-ruins", "forts", "mines",
                                                                     "military-camps", "ships", "docks-and-lighthouses",
                                                                     "daedric-shrines", "towers", "camps", "caves", "landmarks", "settlements",
                                                                     "shrines", "dragon-mounds", "inns", "stables")]
    quests = [i for i in items.values() if i.checklist.startswith("quests-")]
    assert {mode.checklists[i.checklist].group for i in quests} == {"Quests"}
    # A quest is done at any stage that finishes it. Those whose pages list no such stage, and
    # those the game runs as one quest (every fort siege), are left to tick by hand.
    assert sum(1 for i in quests if not i.save) == 31
    for item in items.values():
        if item in ach:
            continue
        if item in places:
            assert not item.save  # nothing in a save to read for these yet
        elif item in quests or item.checklist == "aetherium":  # Lost to the Ages's stages
            assert not item.save or re.fullmatch(
                r"quest:[A-Z0-9_]+:\d+(\|[A-Z0-9_]+:\d+)*", item.save), item.key
        elif item.checklist == "unique-weapons-and-armour" and not item.save:
            continue  # its has: fact already ticks another list (a mask, a quest reward)
        else:
            # Alternatives may name their own kind: a book read, a quest done.
            assert re.fullmatch(r"(read|has|taken):[0-9A-F]{8}(\|((read|has|taken):)?[0-9A-F]{8})*"
                                r"(\|quest:[A-Z0-9_]+:\d+)?", item.save or ""), item.key
        assert item.links and item.links[0].startswith("https://en.uesp.net/wiki/Skyrim:")
        assert "[[" not in (item.notes or "") and "{{" not in (item.notes or "")


def test_bg3_wiki_importer_builds_the_achievements_checklist(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_bg3_wiki", REPO_PACKS.parent / "tools" / "import_bg3_wiki.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    def row(name, desc, hidden=""):
        return (f'<tr>\n<td><span><img src="x.jpg"></span>\n</td>\n<td><a href="/wiki/G">{name}</a>'
                f'<span class="anchor" id="x"></span>\n</td>\n<td>{desc}\n</td>\n<td>{hidden}\n</td></tr>\n')
    page = ('<script>{"wgRevisionId":123}</script><table class="wikitable sortable">\n<tbody><tr>\n<th>Icon\n</th>'
            '<th>Name\n</th><th>Description\n</th><th>Hidden\n</th></tr>\n'
            + row("Action Surge", "Make <a href=\"/wiki/X\">five</a> attacks.<sup class=\"reference\">[1]</sup>")
            + row("A Grym Fate", "Kill the Golem &amp; win.", "Yes")
            + row("Foehammer", "Finish Honour mode.", "Yes (GOG)") + "</tbody></table>")
    assert tool.achievements(page) == [
        {"name": "Action Surge", "notes": "Make five attacks.", "hidden": False},
        {"name": "A Grym Fate", "notes": "Kill the Golem & win.", "hidden": True},
        {"name": "Foehammer", "notes": "Finish Honour mode.", "hidden": False}]  # hidden on GOG only
    with pytest.raises(SystemExit, match="no table"):
        tool.achievements("<p>x</p>")
    with pytest.raises(SystemExit, match="2 cells"):
        tool.achievements('<table class="wikitable"><tr><th>a</th></tr><tr><td>1</td><td>2</td></tr></table>')

    # Without a Steam schema the entries are ticked by hand; hidden ones are secret.
    items = tool.achievements_checklist(page)["sections"][0]["items"]
    assert items[1] == {"id": "a-grym-fate", "name": "A Grym Fate", "secret": True, "notes": "Kill the Golem & win.",
                        "links": ["https://bg3.wiki/wiki/Achievements#A_Grym_Fate"]}
    assert not any("steam" in i for i in items)
    # With one, each takes its API name by display name, and an unknown name stops the run.
    schema = {"game": {"availableGameStats": {"achievements": [
        {"name": f"ACH_{n}", "displayName": n} for n in ("Action Surge", "A Grym Fate", "Foehammer")]}}}
    items = tool.achievements_checklist(page, schema)["sections"][0]["items"]
    assert [i["steam"] for i in items] == ["ACH_Action Surge", "ACH_A Grym Fate", "ACH_Foehammer"]
    with pytest.raises(SystemExit, match="not in the Steam schema"):
        tool.achievements_checklist(page, {"game": {"availableGameStats": {"achievements": []}}})

    src = tmp_path / "src"
    src.mkdir()
    (src / "Achievements.html").write_text(page, encoding="utf-8")
    tool.main([str(src), str(tmp_path / "packs")])
    written = yaml.safe_load((tmp_path / "packs" / "bg3" / "main" / "checklists" / "achievements.yaml").read_text())
    assert [i["id"] for i in written["sections"][0]["items"]] == ["action-surge", "a-grym-fate", "foehammer"]
    assert "(rev 123)" in (tmp_path / "packs" / "bg3" / "main" / "checklists" / "achievements.yaml").read_text()


def test_bg3_pack_has_the_wikis_54_achievements_and_no_steam_names_yet():
    mode = load_game(REPO_PACKS / "bg3").modes["main"]
    items = [i for i in mode.checklist_items().values() if i.checklist == "achievements"]
    assert len(items) == 54 and sum(1 for i in items if i.secret) == 29
    assert not any(i.steam for i in items)  # the wiki gives none: see tools/import_bg3_wiki.py --schema
    assert all(i.links and i.links[0].startswith("https://bg3.wiki/wiki/") for i in items)


def _webp(kind: bytes, width: int, height: int) -> bytes:
    """The start of a WebP file of the given kind and size, as far as its size is read."""
    import struct
    if kind == b"VP8X":
        chunk = b"\0\0\0\0" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    elif kind == b"VP8L":
        chunk = b"\x2f" + struct.pack("<I", (width - 1) | ((height - 1) << 14)) + b"\0" * 5
    else:
        chunk = b"\0\0\0\x9d\x01\x2a" + struct.pack("<HH", width, height)  # frame tag, start code
    return b"RIFF\0\0\0\0WEBP" + kind + b"\0\0\0\0" + chunk + b"\0" * 8


def test_bg3_maps_tool_checks_robots_sizes_and_bot_checks(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("add_bg3_maps", REPO_PACKS.parent / "tools" / "add_bg3_maps.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    for kind in (b"VP8X", b"VP8L", b"VP8 "):
        assert tool.webp_size(_webp(kind, 1438, 1222)) == (1438, 1222), kind
    assert tool.webp_size(b"<html>Just a moment...</html>" * 3) is None
    assert tool.allowed(["/w/images/a.webp", "/w/api.php"], "User-agent: *\nDisallow: /w/api.php\n") == ["/w/api.php"]

    served = {name: _webp(b"VP8X", w, h) for name, (_, w, h) in tool.MAPS.items()}
    monkeypatch.setattr(tool, "DELAY", 0)

    def fake_get(url):
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nDisallow: /w/api.php\n"
        return served[url.rsplit("/", 1)[-1]]
    monkeypatch.setattr(tool, "get", fake_get)
    tool.main([str(tmp_path)])
    folder = tmp_path / "bg3" / "assets" / "bg3-wiki"
    assert sorted(p.name for p in folder.iterdir()) == sorted(tool.MAPS)  # no .part files left
    # The sizes are the ones the pack declares.
    game = load_game(REPO_PACKS / "bg3")
    assert {m.url.rsplit("/", 1)[-1]: (m.bounds[1][1], -m.bounds[0][0]) for m in game.maps.values()} == {
        name: (w, h) for name, (_, w, h) in tool.MAPS.items()}

    # robots.txt disallowing the images, a bot check, or a changed size each stop the run.
    monkeypatch.setattr(tool, "get", lambda url: b"User-agent: *\nDisallow: /w/images/\n" if url.endswith("robots.txt") else b"")
    with pytest.raises(SystemExit, match="robots.txt disallows"):
        tool.main([str(tmp_path / "a")])
    served[next(iter(tool.MAPS))] = b"<html>Checking your browser</html>" * 3
    monkeypatch.setattr(tool, "get", fake_get)
    with pytest.raises(SystemExit, match="not a WebP.*not working round it"):
        tool.main([str(tmp_path / "b")])
    served[next(iter(tool.MAPS))] = _webp(b"VP8X", 10, 10)
    with pytest.raises(SystemExit, match="game.yaml declares"):
        tool.main([str(tmp_path / "c")])


def test_bg3_pack_has_four_image_maps_that_work_without_the_images(tmp_path):
    """The maps are Larian's art, so the repo has none: the pack loads, serves a map once the tool has
    put its image in the data volume, and the maps are in the mode."""
    game = load_game(REPO_PACKS / "bg3")
    assert list(game.maps) == ["wilderness", "underdark", "shadow-cursed-lands", "lower-city"]
    assert all(m.kind == "image" for m in game.maps.values())
    assert list(game.modes["main"].maps) == list(game.maps)
    assert not list((REPO_PACKS / "bg3").rglob("*.webp"))
    packs = tmp_path / "packs"
    shutil.copytree(REPO_PACKS / "bg3", packs / "bg3")
    image = packs / "bg3" / "assets" / "bg3-wiki" / "Map_Underdark_A_Terrain_Tex.webp"
    image.parent.mkdir(parents=True)
    image.write_bytes(_webp(b"VP8X", 896, 896))
    c = TestClient(create_app(packs, tmp_path / "db.sqlite"))
    underdark = c.get("/api/games/bg3/modes/main").json()["maps"][1]
    assert underdark["id"] == "underdark" and underdark["url"] == "/api/games/bg3/assets/bg3-wiki/Map_Underdark_A_Terrain_Tex.webp"
    assert c.get(underdark["url"]).content == image.read_bytes()


def test_bg3_sharp_tiles_cover_the_image_grid_and_styles_are_local_and_default(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("add_bg3_maps", REPO_PACKS.parent / "tools" / "add_bg3_maps.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    import yaml

    assert tool.map_id("Map_Shadow-Cursed_Lands_A_Terrain_Tex.webp") == "shadow-cursed-lands"
    assert tool.map_id("Map_Lower_City_A_Terrain_Tex.webp") == "lower-city"
    # Zoom 0 is the image's own size: 1438 x 1222 needs 6 x 5 tiles, and 4x needs 23 x 20.
    assert tool.tile_grid(1438, 1222, 0) == (6, 5) and tool.tile_grid(1438, 1222, 2) == (23, 20)
    assert tool.tile_extent(1438, 1222, 0, 0, 0) == ((0, 0, 256, 256), (256, 256))
    assert tool.tile_extent(1438, 1222, 0, 6, 0) is None
    box, size = tool.tile_extent(1438, 1222, 2, 22, 19)  # the corner tile is clipped to the image
    assert box[2] == 1438 and box[3] == 1222 and size[0] < 256 and size[1] < 256

    # The styles file puts Sharp first and default, keeps a server's other style and drops its default.
    old = yaml.safe_dump({"underdark": [{"id": "mine", "name": "Mine", "default": True, "tiles": {"url": "m/{z}/{x}_{y}.webp"}}]})
    styles = yaml.safe_load(tool.styles_yaml(old))
    assert [s["id"] for s in styles["underdark"]] == ["sharp", "mine"]
    assert styles["underdark"][0]["default"] is True and "default" not in styles["underdark"][1]
    assert set(styles) == {tool.map_id(n) for n in tool.MAPS}
    # Flags: anything else prints the usage.
    for bad in (["--nope", str(tmp_path)], ["--sharp", "--sharp-only", str(tmp_path)], []):
        with pytest.raises(SystemExit):
            tool.main(bad)
    # --sharp-only without the downloaded images says so (or needs Pillow).
    with pytest.raises(SystemExit):
        tool.main(["--sharp-only", str(tmp_path)])

    # The pack's zoom limits match the tool's pyramid depth.
    game = load_game(REPO_PACKS / "bg3")
    assert all(m.max_zoom == tool.MAX_ZOOM for m in game.maps.values())


def test_rdr2_stats_dump_tool_lists_records_and_changes(tmp_path, monkeypatch, capsys):
    import importlib.util
    from cairn import saves
    spec = importlib.util.spec_from_file_location("rdr2_stats_dump", REPO_PACKS.parent / "tools" / "rdr2_stats_dump.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    saves_by_name = {
        "a": [(1, 2, 5, 0.0), (3, 4, 0, 0.0), (5, 6, 0, 0.0)],
        "b": [(1, 2, 7, 0.0), (3, 4, 0, 0.0), (7, 8, 1, 0.0)],
    }
    monkeypatch.setattr(saves, "rdr2_key", lambda: b"k" * 32)
    monkeypatch.setattr(saves, "rdr2_stats", lambda data, key: saves_by_name[data.decode()])
    for name in saves_by_name:
        (tmp_path / name).write_bytes(name.encode())
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "a")])
    mod.main()
    out = capsys.readouterr().out
    assert "1 stat records that aren't zero (of 3)" in out and "0x00000001" in out and "0x00000003" not in out
    assert mod.label(saves.joaat("KILLS")) == "0x9752184e KILLS" and mod.label(1) == "0x00000001"
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "a"), str(tmp_path / "b")])
    mod.main()
    out = capsys.readouterr().out
    assert "3 stat records changed" in out and "was 5" in out and "0x00000007" in out and "0x00000003" not in out
    monkeypatch.setattr("sys.argv", ["x"])
    with pytest.raises(SystemExit):
        mod.main()


def test_rdr2_poker_challenge_ticks_from_the_win_counter(monkeypatch):
    """Gambler 1 ("Win 5 hands of poker") completed in the game when WINS for POKER_HAND reached 5 (the
    owner's saves, December 2026), so a save with 5 or more wins gives its goal fact."""
    from cairn import saves
    wins, poker = saves.joaat("WINS"), saves.joaat("POKER_HAND")
    other = saves.joaat("DOMINOES_HAND")
    assert (wins, poker) == (0x8F334BA8, 0x9C570679) and other == 0x20C6FD84
    for value, want in ((3, set()), (4, set()), (5, {"stat:poker_hand_wins:5"}), (9, {"stat:poker_hand_wins:5"})):
        monkeypatch.setattr(saves, "rdr2_stats", lambda data, key, v=value: [(wins, poker, v, 0.0), (wins, other, 9, 0.0)])
        assert saves.rdr2_stat_goals(b"", b"") == want
    monkeypatch.setattr(saves, "rdr2_stats", lambda data, key: [(wins, other, 9, 0.0)])  # dominoes wins don't count
    assert saves.rdr2_stat_goals(b"", b"") == set()
    # The pack links the step to that fact, and the fact key is kept as written (not hashed).
    item = next(i for s in load_game(REPO_PACKS / "rdr2").modes["story"].checklists["challenges"].sections
                for i in s.items if i.id == "gambler-1")
    assert item.save == "stat:poker_hand_wins:5" and saves.rdr2_fact_key(item.save) == item.save
    assert "challenge goal reached" in saves.describe({"stat:poker_hand_wins:5"}, "SRDR30000")


def test_rdr2_save_diff_tool_lists_changed_records_and_skips_noise(monkeypatch, capsys):
    import importlib.util
    from cairn import saves
    spec = importlib.util.spec_from_file_location("rdr2_save_diff", REPO_PACKS.parent / "tools" / "rdr2_save_diff.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def rec(a: int, b: int) -> bytes:
        return a.to_bytes(4, "big") + b.to_bytes(4, "big")
    fields = [(0x11111111, 0, 0, 0), (0x22222222, 0, 4, 0)]
    stat_fields = [(saves.RDR2_STAT_KEY, 0, 0, 0), (saves.RDR2_STAT_VALUE, 0, 8, 0)]
    before = {1: (fields, [rec(1, 5), rec(2, 7)]), 2: (fields, [rec(9, 9)]), 3: (stat_fields, [rec(0, 0)]),
              4: (fields, [rec(i, 0) for i in range(30)])}
    after = {1: (fields, [rec(1, 6), rec(2, 7)]), 2: (fields, [rec(9, 9)]), 3: (stat_fields, [rec(0, 1)]),
             4: (fields, [rec(i, 1) for i in range(30)])}
    lines = mod.diff(before, after)
    text = "\n".join(lines)
    assert "table 0x00000001: 2 -> 2 records" in text and "- 11111111@0=0x00000001 (1)  22222222@4=0x00000005 (5)" in text
    assert "+ 11111111@0=0x00000001 (1)  22222222@4=0x00000006 (6)" in text
    assert "table 0x00000002" not in text  # unchanged
    assert "table 0x00000003" not in text  # the stat table has its own tool
    assert "60 differ, not listed" in text  # noise is counted, not listed
    assert "table 0x00000003" in "\n".join(mod.diff(before, after, every=True))
    monkeypatch.setattr(saves, "rdr2_key", lambda: b"k" * 32)
    monkeypatch.setattr(saves, "rdr2_struct_records", lambda data, key: {b"a": before, b"b": after}[data])
    monkeypatch.setattr("sys.argv", ["x"])
    with pytest.raises(SystemExit):
        mod.main()
