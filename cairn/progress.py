"""Per-profile progress: which markers have been found, stored in SQLite.

Progress is a set of found marker keys per (profile, pack). Percentages are
computed from that set against the pack, never stored, so editing a pack
cannot leave stale totals behind.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .packs import Pack

SCHEMA = """
CREATE TABLE IF NOT EXISTS found (
    profile    TEXT NOT NULL,
    pack       TEXT NOT NULL,
    marker     TEXT NOT NULL,
    found_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (profile, pack, marker)
);
"""


class ProgressStore:
    def __init__(self, db_path: Path | str):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)

    def found(self, profile: str, pack_id: str) -> set[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT marker FROM found WHERE profile = ? AND pack = ?", (profile, pack_id)
            ).fetchall()
        return {r[0] for r in rows}

    def set_found(self, profile: str, pack_id: str, marker_key: str, found: bool) -> None:
        with self._lock, self._conn:
            if found:
                self._conn.execute(
                    "INSERT OR IGNORE INTO found (profile, pack, marker) VALUES (?, ?, ?)",
                    (profile, pack_id, marker_key),
                )
            else:
                self._conn.execute(
                    "DELETE FROM found WHERE profile = ? AND pack = ? AND marker = ?",
                    (profile, pack_id, marker_key),
                )

    def reset(self, profile: str, pack_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM found WHERE profile = ? AND pack = ?", (profile, pack_id)
            )


def summarise(pack: Pack, found: set[str]) -> dict:
    """Roll found markers up into per-category and overall progress.

    Only tracked categories count. Found keys for markers no longer in the
    pack are ignored rather than deleted, so a marker that is removed and
    later restored keeps its state.
    """
    per_cat = {}
    total_found = total = 0
    for cat in pack.categories.values():
        if not cat.tracked:
            continue
        keys = [k for k, m in pack.markers.items() if m.category == cat.id]
        n_found = sum(1 for k in keys if k in found)
        # expected_total covers markers nobody has placed yet.
        n_total = max(len(keys), cat.expected_total or 0)
        per_cat[cat.id] = {"found": n_found, "total": n_total, "placed": len(keys)}
        total_found += n_found
        total += n_total
    return {
        "found": total_found,
        "total": total,
        "percent": round(100 * total_found / total, 1) if total else 0.0,
        "categories": per_cat,
    }
