"""Per-profile progress: which items are done, stored in SQLite.

Progress is a set of done item keys per (profile, game, mode). Item keys
carry a type prefix ("marker:<category>/<id>"), so checklist entries and
other item types can share the table. Percentages are computed from that
set against the pack and never stored, so editing a pack cannot leave stale
totals behind.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from .packs import Mode

log = logging.getLogger("cairn")

SCHEMA_VERSION = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS done (
    profile  TEXT NOT NULL,
    game     TEXT NOT NULL,
    mode     TEXT NOT NULL,
    item     TEXT NOT NULL,
    done_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (profile, game, mode, item)
);
CREATE TABLE IF NOT EXISTS notes (
    profile  TEXT NOT NULL,
    game     TEXT NOT NULL,
    mode     TEXT NOT NULL,
    item     TEXT NOT NULL,
    text     TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (profile, game, mode, item)
);
CREATE TABLE IF NOT EXISTS settings (
    profile  TEXT NOT NULL,
    game     TEXT NOT NULL,
    mode     TEXT NOT NULL,
    key      TEXT NOT NULL,
    value    TEXT NOT NULL,
    PRIMARY KEY (profile, game, mode, key)
);
"""

# Maps a pre-format-1 pack id to (game id, mode id), or None if unknown.
LegacyResolver = Callable[[str], "tuple[str, str] | None"]


class ProgressStore:
    def __init__(self, db_path: Path | str, resolve_legacy: LegacyResolver | None = None):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=10)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            if self._version() < 1:
                self._migrate_v0(resolve_legacy or (lambda _: None))
                self._conn.execute("PRAGMA user_version = 1")
            if self._version() < 2:
                # Where a done mark came from ("user", "steam"), and items the user
                # unticked, which sync must then leave alone.
                self._conn.execute("ALTER TABLE done ADD COLUMN source TEXT NOT NULL DEFAULT 'user'")
                self._conn.execute(
                    "CREATE TABLE IF NOT EXISTS dismissed (profile TEXT NOT NULL, game TEXT NOT NULL,"
                    " mode TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY (profile, game, mode, item))"
                )
                self._conn.execute("PRAGMA user_version = 2")
            if self._version() < 3:
                # The player's own notes on items: created by SCHEMA above.
                self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _version(self) -> int:
        return self._conn.execute("PRAGMA user_version").fetchone()[0]

    def _migrate_v0(self, resolve: LegacyResolver) -> None:
        """Version 0 stored found(profile, pack, marker) with marker = '<category>/<id>'.
        Rows whose pack maps to a mode are copied across; the old table is kept
        as found_v0 so nothing is lost."""
        has_old = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'found'"
        ).fetchone()
        if not has_old:
            return
        rows = self._conn.execute("SELECT profile, pack, marker, found_at FROM found").fetchall()
        moved = skipped = 0
        for profile, pack, marker, found_at in rows:
            target = resolve(pack)
            if target is None:
                skipped += 1
                continue
            self._conn.execute(
                "INSERT OR IGNORE INTO done (profile, game, mode, item, done_at) VALUES (?, ?, ?, ?, ?)",
                (profile, target[0], target[1], f"marker:{marker}", found_at),
            )
            moved += 1
        self._conn.execute("ALTER TABLE found RENAME TO found_v0")
        log.warning("Migrated %d progress rows to schema 1 (%d with unknown packs kept in found_v0)", moved, skipped)

    def done(self, profile: str, mode: Mode) -> set[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT item FROM done WHERE profile = ? AND game = ? AND mode = ?",
                (profile, mode.game.id, mode.id),
            ).fetchall()
        return {r[0] for r in rows}

    def set_done(self, profile: str, mode: Mode, item: str, done: bool) -> None:
        """A change made by the player. Unticking also tells sync to leave the
        item alone from now on; ticking it again lifts that."""
        ids = (profile, mode.game.id, mode.id, item)
        with self._lock, self._conn:
            if done:
                self._conn.execute(
                    "INSERT OR IGNORE INTO done (profile, game, mode, item, source) VALUES (?, ?, ?, ?, 'user')", ids
                )
                self._conn.execute(
                    "DELETE FROM dismissed WHERE profile = ? AND game = ? AND mode = ? AND item = ?", ids
                )
            else:
                self._conn.execute(
                    "DELETE FROM done WHERE profile = ? AND game = ? AND mode = ? AND item = ?", ids
                )
                self._conn.execute("INSERT OR IGNORE INTO dismissed VALUES (?, ?, ?, ?)", ids)

    def apply_sync(self, profile: str, mode: Mode, items: set[str], source: str,
                   when: dict[str, str] | None = None) -> list[str]:
        """Mark items done on behalf of a sync source. Never unticks anything and
        skips items the player has unticked. Returns the keys newly marked.

        `when` gives the real time an item was done, where the source knows it
        ("2026-01-31T12:00:00Z": a Steam unlock time, a save's date). New marks
        get it instead of now, and a mark made later than it moves back to it."""
        when = when or {}
        with self._lock, self._conn:
            params = (profile, mode.game.id, mode.id)
            skip = {r[0] for r in self._conn.execute(
                "SELECT item FROM done WHERE profile = ? AND game = ? AND mode = ?"
                " UNION SELECT item FROM dismissed WHERE profile = ? AND game = ? AND mode = ?",
                params + params,
            )}
            added = sorted(items - skip)
            now = self._conn.execute("SELECT strftime('%Y-%m-%dT%H:%M:%SZ', 'now')").fetchone()[0]
            self._conn.executemany(
                "INSERT INTO done (profile, game, mode, item, source, done_at) VALUES (?, ?, ?, ?, ?, ?)",
                [(*params, key, source, min(when.get(key, now), now)) for key in added],
            )
            self._conn.executemany(
                "UPDATE done SET done_at = ? WHERE profile = ? AND game = ? AND mode = ? AND item = ? AND done_at > ?",
                [(at, *params, key, at) for key, at in when.items() if key in items and key not in added],
            )
        return added

    def history(self, profile: str, mode: Mode, limit: int | None = None) -> list[tuple[str, str, str]]:
        """(item, done_at, source) for done items, newest first. Unticking deletes the
        row, so this is when each item still done was marked, not a log of changes."""
        with self._lock:
            return self._conn.execute(
                "SELECT item, done_at, source FROM done WHERE profile = ? AND game = ? AND mode = ?"
                " ORDER BY done_at DESC, item LIMIT ?",
                (profile, mode.game.id, mode.id, -1 if limit is None else limit),
            ).fetchall()

    def notes(self, profile: str, mode: Mode) -> dict[str, str]:
        """The player's own notes, by item key."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT item, text FROM notes WHERE profile = ? AND game = ? AND mode = ?",
                (profile, mode.game.id, mode.id),
            ).fetchall()
        return dict(rows)

    def set_note(self, profile: str, mode: Mode, item: str, text: str) -> None:
        """Saves a note; an empty one deletes it."""
        ids = (profile, mode.game.id, mode.id, item)
        with self._lock, self._conn:
            if text:
                self._conn.execute(
                    "INSERT INTO notes (profile, game, mode, item, text) VALUES (?, ?, ?, ?, ?)"
                    " ON CONFLICT (profile, game, mode, item) DO UPDATE SET text = excluded.text,"
                    " updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')",
                    (*ids, text),
                )
            else:
                self._conn.execute("DELETE FROM notes WHERE profile = ? AND game = ? AND mode = ? AND item = ?", ids)

    def sources(self, profile: str, mode: Mode) -> dict[str, str]:
        """Done items that were marked by a sync source, with that source."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT item, source FROM done WHERE profile = ? AND game = ? AND mode = ? AND source != 'user'",
                (profile, mode.game.id, mode.id),
            ).fetchall()
        return dict(rows)

    def move_items(self, mode: Mode, moves: dict[str, str]) -> int:
        """Re-key saved progress for items a pack moved ({old key: new key}): done marks,
        unticks and notes, for every profile. Where both keys have a row the new one
        stays and the old goes. Returns the number of rows moved."""
        moved = 0
        with self._lock, self._conn:
            for table in ("done", "dismissed", "notes"):
                for old, new in moves.items():
                    ids = (mode.game.id, mode.id)
                    moved += self._conn.execute(
                        f"UPDATE OR IGNORE {table} SET item = ? WHERE game = ? AND mode = ? AND item = ?",
                        (new, *ids, old),
                    ).rowcount
                    self._conn.execute(f"DELETE FROM {table} WHERE game = ? AND mode = ? AND item = ?", (*ids, old))
        return moved

    # ---- backup ----

    def export_profile(self, profile: str) -> dict:
        """All of a profile's progress, every game and mode, as plain data (BACKUP_FORMAT)."""
        with self._lock:
            done = self._conn.execute(
                "SELECT game, mode, item, done_at, source FROM done WHERE profile = ? ORDER BY game, mode, done_at, item",
                (profile,),
            ).fetchall()
            dismissed = self._conn.execute(
                "SELECT game, mode, item FROM dismissed WHERE profile = ? ORDER BY game, mode, item", (profile,)
            ).fetchall()
            notes = self._conn.execute(
                "SELECT game, mode, item, text FROM notes WHERE profile = ? ORDER BY game, mode, item", (profile,)
            ).fetchall()
            settings = self._conn.execute(
                "SELECT game, mode, key, value FROM settings WHERE profile = ? AND game != '' AND key IN ("
                + ",".join("?" * len(BACKUP_SETTINGS)) + ") ORDER BY game, mode, key",
                (profile, *BACKUP_SETTINGS),
            ).fetchall()
        return {
            "done": [dict(zip(("game", "mode", "item", "done_at", "source"), r)) for r in done],
            "dismissed": [dict(zip(("game", "mode", "item"), r)) for r in dismissed],
            "settings": [dict(zip(("game", "mode", "key", "value"), r)) for r in settings],
            "notes": [dict(zip(("game", "mode", "item", "text"), r)) for r in notes],
        }

    def restore_profile(self, profile: str, data: dict) -> dict[str, int]:
        """Adds a backup's progress to a profile. Nothing is removed or unticked: entries
        already done keep their date, an untick in the backup only applies to entries
        that aren't done here, and settings here win. Returns how many rows were added.
        `data` must already be checked (check_backup)."""
        added = {"done": 0, "dismissed": 0, "settings": 0, "notes": 0}
        with self._lock, self._conn:
            for r in data["done"]:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO done (profile, game, mode, item, done_at, source) VALUES (?, ?, ?, ?, ?, ?)",
                    (profile, r["game"], r["mode"], r["item"], r["done_at"], r["source"]),
                )
                added["done"] += cur.rowcount
            for r in data["dismissed"]:
                ids = (profile, r["game"], r["mode"], r["item"])
                if self._conn.execute(
                    "SELECT 1 FROM done WHERE profile = ? AND game = ? AND mode = ? AND item = ?", ids
                ).fetchone():
                    continue
                added["dismissed"] += self._conn.execute("INSERT OR IGNORE INTO dismissed VALUES (?, ?, ?, ?)", ids).rowcount
            for r in data["settings"]:
                cur = self._conn.execute(
                    "INSERT OR IGNORE INTO settings (profile, game, mode, key, value) VALUES (?, ?, ?, ?, ?)",
                    (profile, r["game"], r["mode"], r["key"], r["value"]),
                )
                added["settings"] += cur.rowcount
            for r in data["notes"]:
                cur = self._conn.execute(  # a note already here wins
                    "INSERT OR IGNORE INTO notes (profile, game, mode, item, text) VALUES (?, ?, ?, ?, ?)",
                    (profile, r["game"], r["mode"], r["item"], r["text"]),
                )
                added["notes"] += cur.rowcount
        return added

    def get_profile_setting(self, profile: str, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE profile = ? AND game = '' AND mode = '' AND key = ?",
                (profile, key),
            ).fetchone()
        return row[0] if row else None

    def set_profile_setting(self, profile: str, key: str, value: str | None) -> None:
        with self._lock, self._conn:
            if value is None:
                self._conn.execute(
                    "DELETE FROM settings WHERE profile = ? AND game = '' AND mode = '' AND key = ?", (profile, key)
                )
            else:
                self._conn.execute(
                    "INSERT INTO settings (profile, game, mode, key, value) VALUES (?, '', '', ?, ?)"
                    " ON CONFLICT (profile, game, mode, key) DO UPDATE SET value = excluded.value",
                    (profile, key, value),
                )

    def claim_profile(self, src: str, dst: str) -> bool:
        """Give all of src's progress to dst, but only if dst has none yet. Checked
        and moved in one transaction so two concurrent calls can't both move it.
        Returns whether anything moved."""
        tables = ("done", "settings", "dismissed", "notes")
        with self._lock, self._conn:
            def has(profile: str) -> bool:
                return any(self._conn.execute(f"SELECT 1 FROM {t} WHERE profile = ? LIMIT 1", (profile,)).fetchone()
                           for t in tables)
            if has(dst) or not has(src):
                return False
            for table in tables:
                self._conn.execute(f"UPDATE {table} SET profile = ? WHERE profile = ?", (dst, src))
        return True

    def profiles_with(self, key: str) -> dict[str, str]:
        """Every profile that has a given profile setting, e.g. a linked Steam ID."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT profile, value FROM settings WHERE game = '' AND mode = '' AND key = ?", (key,)
            ).fetchall()
        return dict(rows)

    def reset(self, profile: str, mode: Mode) -> None:
        """Clear done items and the spoiler reveal level. The player's notes stay."""
        with self._lock, self._conn:
            for table in ("done", "settings", "dismissed"):  # notes are kept: they aren't progress
                self._conn.execute(
                    f"DELETE FROM {table} WHERE profile = ? AND game = ? AND mode = ?",
                    (profile, mode.game.id, mode.id),
                )

    def get_setting(self, profile: str, mode: Mode, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE profile = ? AND game = ? AND mode = ? AND key = ?",
                (profile, mode.game.id, mode.id, key),
            ).fetchone()
        return row[0] if row else None

    def set_setting(self, profile: str, mode: Mode, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO settings (profile, game, mode, key, value) VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT (profile, game, mode, key) DO UPDATE SET value = excluded.value",
                (profile, mode.game.id, mode.id, key, value),
            )

    def reveal(self, profile: str, mode: Mode) -> str | None:
        """The furthest spoiler level shown: the saved setting, else the first level."""
        levels = mode.spoiler_ids()
        if not levels:
            return None
        saved = self.get_setting(profile, mode, "reveal")
        return saved if saved in levels else levels[0]

    def reveal_at_least(self, profile: str, mode: Mode, level: str | None) -> None:
        """Raise the reveal level to `level` if it is further on. Completing an item
        means the player has reached its level, so it is no longer a spoiler."""
        levels = mode.spoiler_ids()
        if level is None or level not in levels:
            return
        if levels.index(level) > levels.index(self.reveal(profile, mode)):
            self.set_setting(profile, mode, "reveal", level)


BACKUP_FORMAT = 1
# Mode settings a backup carries: the spoiler reveal level. Sync records ("last import")
# describe this server's runs and stay behind.
BACKUP_SETTINGS = ("reveal",)
BACKUP_MAX_ROWS = 200_000
NOTE_MAX = 2000  # characters in one note
_TEXT = re.compile(r"[\x20-\x7e]{1,200}")  # ids and keys: short printable ASCII
_WHEN = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


class BackupError(ValueError):
    pass


def check_backup(data: object) -> dict:
    """A parsed backup file, checked field by field; raises BackupError saying what's wrong."""
    if not isinstance(data, dict) or data.get("cairn_backup") != BACKUP_FORMAT:
        raise BackupError("not a Cairn backup (or from a newer version of Cairn)")
    out: dict[str, list[dict]] = {}
    fields = {
        "done": ("game", "mode", "item", "done_at", "source"),
        "dismissed": ("game", "mode", "item"),
        "settings": ("game", "mode", "key", "value"),
        "notes": ("game", "mode", "item", "text"),
    }
    for part, names in fields.items():
        rows = data.get(part, [])
        if not isinstance(rows, list) or len(rows) > BACKUP_MAX_ROWS:
            raise BackupError(f"{part!r} must be a list of at most {BACKUP_MAX_ROWS} rows")
        out[part] = []
        for i, row in enumerate(rows):
            short = [n for n in names if n != "text"]
            if not isinstance(row, dict) or not all(isinstance(row.get(n), str) and _TEXT.fullmatch(row[n]) for n in short) \
                    or ("text" in names and not (isinstance(row.get("text"), str) and 0 < len(row["text"]) <= NOTE_MAX)):
                raise BackupError(f"{part} row {i + 1} is incomplete or has a field that isn't short text")
            if part == "done" and not _WHEN.fullmatch(row["done_at"]):
                raise BackupError(f"done row {i + 1}: done_at must look like 2026-01-31T12:00:00Z")
            if part == "settings" and row["key"] not in BACKUP_SETTINGS:
                continue
            out[part].append({n: row[n] for n in names})
    return out


def with_needs(mode: Mode, done: set[str]) -> set[str]:
    """The done set plus every entry whose needs are met ("any 50 animals"). That is
    worked out each time, never stored, so it follows the entries it counts."""
    met = {i.key for i in mode.checklist_items().values()
           if i.needs and sum(1 for k in i.needs[0] if k in done) >= i.needs[1]}
    return done | met


def summarise(mode: Mode, done: set[str]) -> dict:
    """Roll done items up into per-category, per-checklist and overall progress.

    `done` is what's stored; entries whose needs are met count as done too. Only
    tracked categories count. Done keys for items no longer in the pack are ignored
    rather than deleted, so an item that is removed and later restored keeps its state.
    """
    needs = {i.key: {"have": sum(1 for k in i.needs[0] if k in done), "want": i.needs[1], "ticked": i.key in done}
             for i in mode.checklist_items().values() if i.needs}
    done = with_needs(mode, done)
    per_cat = {}
    total_done = total = 0
    for cat in mode.categories.values():
        if not cat.tracked:
            continue
        keys = [k for k, m in mode.markers.items() if m.category == cat.id]
        n_done = sum(1 for k in keys if k in done)
        # expected_total covers markers nobody has placed yet.
        n_total = max(len(keys), cat.expected_total or 0)
        per_cat[cat.id] = {"done": n_done, "total": n_total, "placed": len(keys)}
        total_done += n_done
        total += n_total
    per_list = {}
    for checklist in mode.checklists.values():
        sections = {}
        for sec in checklist.sections:
            sections[sec.id] = {"done": sum(1 for i in sec.items if i.key in done), "total": len(sec.items)}
        n_done = sum(v["done"] for v in sections.values())
        n_total = sum(v["total"] for v in sections.values())
        per_list[checklist.id] = {"done": n_done, "total": n_total, "sections": sections}
        total_done += n_done
        total += n_total
    return {
        "done": total_done,
        "total": total,
        "percent": round(100 * total_done / total, 1) if total else 0.0,
        "categories": per_cat,
        "checklists": per_list,
        "needs": needs,
    }
