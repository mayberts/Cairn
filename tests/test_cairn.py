from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from cairn.app import create_app
from cairn.packs import PackError, PackStore, load_pack, seed_packs

REPO_PACKS = Path(__file__).resolve().parent.parent / "packs"

PACK = {
    "id": "demo",
    "game": "Demo Game",
    "mode": "Story",
    "map": {
        "tiles": {"url": "https://example.invalid/{z}/{x}/{y}.png"},
        "min_zoom": 0,
        "max_zoom": 4,
        "bounds": [[-100, -100], [0, 100]],
        "center": [-50, 0],
        "zoom": 1,
    },
    "variant": {"label": "Cycle", "values": [1, 2]},
    "categories": [
        {"id": "towns", "name": "Towns", "tracked": False},
        {"id": "gems", "name": "Gems", "expected_total": 5},
        {"id": "keys", "name": "Keys"},
    ],
}


def write_pack(root: Path, pack=PACK, markers=None) -> Path:
    d = root / pack["id"]
    (d / "markers").mkdir(parents=True)
    (d / "pack.yaml").write_text(yaml.safe_dump(pack))
    for cat, items in (markers or {}).items():
        (d / "markers" / f"{cat}.yaml").write_text(yaml.safe_dump(items))
    return d


DEFAULT_MARKERS = {
    "towns": [{"id": "hub", "name": "Hub", "pos": [-50, 0]}],
    "gems": [
        {"id": "ruby", "name": "Ruby", "pos": [-10, 10], "variant": 1},
        {"id": "opal", "name": "Opal", "pos": [-20, 20]},
    ],
    "keys": [{"id": "brass", "name": "Brass key", "pos": [-30, 30]}],
}


@pytest.fixture
def client(tmp_path):
    write_pack(tmp_path / "packs", markers=DEFAULT_MARKERS)
    app = create_app(tmp_path / "packs", tmp_path / "cairn.db", editing=True)
    return TestClient(app)


# ---- pack format ----

def test_shipped_packs_are_valid():
    store = PackStore(REPO_PACKS)
    assert {"rdr2", "rdr2-online"} <= set(store.packs)
    assert store.packs["rdr2"].meta["platforms"]["steam"]["app_id"] == 1174180


def test_loads_markers_keyed_by_category(tmp_path):
    pack = load_pack(write_pack(tmp_path, markers=DEFAULT_MARKERS))
    assert set(pack.markers) == {"towns/hub", "gems/ruby", "gems/opal", "keys/brass"}
    assert pack.markers["gems/ruby"].variant == "1"
    assert pack.tracked_keys() == {"gems/ruby", "gems/opal", "keys/brass"}


def test_reports_every_problem_at_once(tmp_path):
    markers = {
        "gems": [
            {"id": "ruby", "pos": [0, 0]},
            {"id": "ruby", "pos": [1, 1]},
            {"id": "Bad Id", "pos": [0, 0]},
            {"id": "nopos"},
            {"id": "odd", "pos": [0, 0], "variant": 9},
        ],
        "ghosts": [{"id": "boo", "pos": [0, 0]}],
    }
    with pytest.raises(PackError) as exc:
        load_pack(write_pack(tmp_path, markers=markers))
    problems = " | ".join(exc.value.problems)
    for expected in ("duplicate id 'ruby'", "invalid id 'Bad Id'", "pos must be", "unknown variant '9'", "no category 'ghosts'"):
        assert expected in problems


def test_pack_id_must_match_directory(tmp_path):
    d = write_pack(tmp_path)
    d.rename(tmp_path / "other")
    with pytest.raises(PackError, match="does not match directory"):
        load_pack(tmp_path / "other")


# ---- progress ----

def test_progress_rolls_up_tracked_categories_only(client):
    r = client.get("/api/packs/demo/progress").json()
    assert r["found"] == []
    # gems: 2 placed but 5 expected; keys: 1; towns untracked.
    assert r["summary"]["total"] == 6
    assert r["summary"]["categories"]["gems"] == {"found": 0, "total": 5, "placed": 2}
    assert "towns" not in r["summary"]["categories"]

    s = client.put("/api/packs/demo/progress", json={"marker": "gems/ruby", "found": True}).json()
    assert s["found"] == 1 and s["categories"]["gems"]["found"] == 1
    assert client.get("/api/packs/demo/progress").json()["found"] == ["gems/ruby"]

    s = client.put("/api/packs/demo/progress", json={"marker": "gems/ruby", "found": False}).json()
    assert s["found"] == 0


def test_cannot_mark_landmarks_or_unknown_markers(client):
    assert client.put("/api/packs/demo/progress", json={"marker": "towns/hub", "found": True}).status_code == 400
    assert client.put("/api/packs/demo/progress", json={"marker": "gems/nope", "found": True}).status_code == 400


def test_progress_is_per_profile(client):
    client.put("/api/packs/demo/progress?profile=alice", json={"marker": "keys/brass", "found": True})
    assert client.get("/api/packs/demo/progress?profile=bob").json()["found"] == []
    assert client.get("/api/packs/demo/progress?profile=alice").json()["found"] == ["keys/brass"]
    assert client.get("/api/packs/demo/progress?profile=../x").status_code == 422


def test_reset(client):
    client.put("/api/packs/demo/progress", json={"marker": "keys/brass", "found": True})
    assert client.delete("/api/packs/demo/progress").json()["found"] == 0
    assert client.get("/api/packs/demo/progress").json()["found"] == []


# ---- editing ----

def test_add_edit_delete_marker_round_trips_to_yaml(client, tmp_path):
    r = client.post("/api/packs/demo/markers", json={
        "category": "gems", "name": "Ruby", "lat": -40, "lng": 5, "notes": "Under the bridge", "variant": "2",
    })
    assert r.status_code == 201
    created = r.json()
    assert created["key"] == "gems/ruby-2"  # "ruby" already taken

    on_disk = yaml.safe_load((tmp_path / "packs/demo/markers/gems.yaml").read_text())
    assert on_disk[-1] == {"id": "ruby-2", "name": "Ruby", "pos": [-40, 5], "notes": "Under the bridge", "variant": "2"}
    # Existing markers survive the rewrite, and the file still loads.
    assert load_pack(tmp_path / "packs/demo").markers["gems/ruby"].name == "Ruby"

    r = client.patch("/api/packs/demo/markers/gems/ruby-2", json={"lat": -41, "name": "Big ruby"})
    assert r.status_code == 200 and r.json()["lat"] == -41 and r.json()["name"] == "Big ruby"

    assert client.delete("/api/packs/demo/markers/gems/ruby-2").status_code == 204
    assert "gems/ruby-2" not in load_pack(tmp_path / "packs/demo").markers
    assert client.delete("/api/packs/demo/markers/gems/ruby-2").status_code == 404


def test_new_category_file_is_created(client, tmp_path):
    (tmp_path / "packs/demo/markers/keys.yaml").unlink()
    r = client.post("/api/packs/demo/markers", json={"category": "keys", "name": "Iron key", "lat": -1, "lng": 1})
    assert r.status_code == 201
    assert (tmp_path / "packs/demo/markers/keys.yaml").exists()


@pytest.mark.parametrize("body, msg", [
    ({"category": "nope", "name": "x", "lat": -1, "lng": 1}, "unknown category"),
    ({"category": "gems", "name": "x", "lat": 50, "lng": 1}, "outside the map"),
    ({"category": "gems", "name": "x", "lat": -1, "lng": 1, "variant": "7"}, "unknown variant"),
])
def test_rejects_bad_markers(client, body, msg):
    r = client.post("/api/packs/demo/markers", json=body)
    assert r.status_code == 400 and msg in r.json()["detail"]


def test_editing_disabled_by_default(tmp_path):
    write_pack(tmp_path / "packs", markers=DEFAULT_MARKERS)
    c = TestClient(create_app(tmp_path / "packs", tmp_path / "db.sqlite", editing=False))
    assert c.get("/api/config").json() == {"editing": False}
    r = c.post("/api/packs/demo/markers", json={"category": "gems", "name": "x", "lat": -1, "lng": 1})
    assert r.status_code == 403


def test_serves_ui(client):
    assert "<title>Cairn</title>" in client.get("/").text
    assert client.get("/app.js").status_code == 200
    assert client.get("/api/packs").json() == [{"id": "demo", "game": "Demo Game", "mode": "Story"}]


def test_seed_copies_missing_packs_without_overwriting(tmp_path):
    seed = tmp_path / "seed"
    write_pack(seed, markers=DEFAULT_MARKERS)
    other = dict(PACK, id="other")
    write_pack(seed, pack=other)
    target = tmp_path / "data" / "packs"
    assert seed_packs(target, seed) == ["demo", "other"]

    edited = target / "demo" / "markers" / "keys.yaml"
    edited.write_text("[]")
    assert seed_packs(target, seed) == []
    assert edited.read_text() == "[]"


def test_seeding_on_startup(tmp_path, monkeypatch):
    write_pack(tmp_path / "seed", markers=DEFAULT_MARKERS)
    monkeypatch.setenv("CAIRN_SEED_PACKS_DIR", str(tmp_path / "seed"))
    c = TestClient(create_app(tmp_path / "data" / "packs", tmp_path / "data" / "c.db"))
    assert c.get("/api/health").json() == {"status": "ok", "packs": 1}
    assert (tmp_path / "data" / "packs" / "demo" / "pack.yaml").exists()
