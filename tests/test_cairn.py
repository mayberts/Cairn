import sqlite3
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from cairn.app import create_app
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


def write_game(root: Path, game=GAME, modes=None) -> Path:
    """modes: {mode_id: (mode_dict, markers_dict)}"""
    d = root / game["id"]
    d.mkdir(parents=True)
    (d / "game.yaml").write_text(yaml.safe_dump(game))
    for mode_id, (mode, markers) in (modes if modes is not None else {"main": (MODE, MARKERS)}).items():
        md = d / mode_id
        (md / "markers").mkdir(parents=True)
        (md / "mode.yaml").write_text(yaml.safe_dump(mode))
        for cat, items in (markers or {}).items():
            (md / "markers" / f"{cat}.yaml").write_text(yaml.safe_dump(items))
    return d


@pytest.fixture
def packs(tmp_path):
    root = tmp_path / "packs"
    d = write_game(root)
    (d / "assets" / "maps").mkdir(parents=True)
    (d / "assets" / "maps" / "farm.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "secret.txt").write_text("nope")
    # A checklist-only game: no maps at all.
    write_game(
        root,
        game={"format": 1, "id": "jrpg", "name": "Quest Game"},
        modes={"main": ({"id": "main", "name": "Main", "categories": [{"id": "quests", "name": "Quests"}]}, {})},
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
    assert mode.tracked_keys() == {"marker:forage/leek", "marker:forage/daffodil", "marker:notes/note-1"}


def test_image_maps_use_pixel_bounds_and_resolve_asset_urls(client):
    maps = client.get(BASE).json()["maps"]
    farm, town = maps
    assert farm["kind"] == "image" and farm["bounds"] == [[-600, 0], [0, 800]]
    assert farm["url"] == "/api/games/valley/assets/maps/farm.png"
    assert town["url"] == "https://example.invalid/town.png"
    assert client.get(farm["url"]).content == b"\x89PNG fake"
    assert client.get("/api/games/valley/assets/../../secret.txt").status_code == 404
    assert client.get("/api/games/valley/assets/maps/missing.png").status_code == 404


def test_game_without_maps(client):
    detail = client.get("/api/games/jrpg/modes/main").json()
    assert detail["maps"] == [] and detail["markers"] == []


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
    # forage: 2 placed but 5 expected; notes: 1; landmarks untracked.
    assert r["summary"]["total"] == 6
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
    assert client.delete(BASE + "/progress").json()["done"] == 0
    assert client.get(BASE + "/progress").json()["done"] == []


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
    assert c.get("/api/config").json() == {"editing": False}
    r = c.post(BASE + "/markers", json={"category": "forage", "name": "x", "lat": -1, "lng": 1})
    assert r.status_code == 403


# ---- install and upgrade ----

def test_seed_copies_missing_games_without_overwriting(tmp_path):
    seed = tmp_path / "seed"
    write_game(seed)
    write_game(seed, game={**GAME, "id": "other"})
    target = tmp_path / "data" / "packs"
    assert seed_packs(target, seed) == ["other", "valley"]

    edited = target / "valley" / "main" / "markers" / "notes.yaml"
    edited.write_text("[]")
    assert seed_packs(target, seed) == []
    assert edited.read_text() == "[]"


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
        {"id": "jrpg", "name": "Quest Game", "modes": [{"id": "main", "name": "Main"}]},
        {"id": "valley", "name": "Valley Game", "modes": [{"id": "main", "name": "Main"}]},
    ]
