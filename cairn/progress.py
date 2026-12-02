"""Per-profile progress: which items are done, stored in SQLite.

Progress is a set of done item keys per (profile, game, mode). Item keys
carry a type prefix ("marker:<category>/<id>"), so checklist entries and
other item types can share the table. Percentages are computed from that
set against the pack and never stored, so editing a pack cannot leave stale
totals behind.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from .packs import Mode

log = logging.getLogger("cairn")

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS done (
    profile  TEXT NOT NULL,
    game     TEXT NOT NULL,
    mode     TEXT NOT NULL,
    item     TEXT NOT NULL,
    done_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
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

    def apply_sync(self, profile: str, mode: Mode, items: set[str], source: str) -> list[str]:
        """Mark items done on behalf of a sync source. Never unticks anything and
        skips items the player has unticked. Returns the keys newly marked."""
        with self._lock, self._conn:
            params = (profile, mode.game.id, mode.id)
            skip = {r[0] for r in self._conn.execute(
                "SELECT item FROM done WHERE profile = ? AND game = ? AND mode = ?"
                " UNION SELECT item FROM dismissed WHERE profile = ? AND game = ? AND mode = ?",
                params + params,
            )}
            added = sorted(items - skip)
            self._conn.executemany(
                "INSERT INTO done (profile, game, mode, item, source) VALUES (?, ?, ?, ?, ?)",
                [(*params, key, source) for key in added],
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

    def sources(self, profile: str, mode: Mode) -> dict[str, str]:
        """Done items that were marked by a sync source, with that source."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT item, source FROM done WHERE profile = ? AND game = ? AND mode = ? AND source != 'user'",
                (profile, mode.game.id, mode.id),
            ).fetchall()
        return dict(rows)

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
        tables = ("done", "settings", "dismissed")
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
        """Clear done items and the spoiler reveal level."""
        with self._lock, self._conn:
            for table in ("done", "settings", "dismissed"):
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


def summarise(mode: Mode, done: set[str]) -> dict:
    """Roll done items up into per-category, per-checklist and overall progress.

    Only tracked categories count. Done keys for items no longer in the
    pack are ignored rather than deleted, so an item that is removed and
    later restored keeps its state.
    """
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
    }
