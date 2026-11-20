"""SQLite storage. One Store is shared by the tracker thread and the GUI thread.

Schema (create if missing, in __init__):
    usage(day TEXT, kind TEXT, name TEXT, seconds REAL NOT NULL DEFAULT 0,
          PRIMARY KEY(day, kind, name))
        day  = 'YYYY-MM-DD' local date, kind = 'app' or 'site'
    exclusions(kind TEXT, value TEXT, PRIMARY KEY(kind, value))
        kind = 'app' or 'site'; value stored lower-case and stripped
    settings(key TEXT PRIMARY KEY, value TEXT)
    apps(name TEXT PRIMARY KEY, path TEXT)      -- exe path per app name, for icons
"""
from __future__ import annotations

import os
import sqlite3
import threading

KINDS = ("app", "site")


def default_db_path() -> str:
    """%LOCALAPPDATA%\\Screentime\\screentime.db; creates the folder."""
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Screentime")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "screentime.db")


class Store:
    def __init__(self, path: str) -> None:
        """Open (or create) the database at path (":memory:" allowed). One connection with
        check_same_thread=False; every method holds self._lock. WAL mode for files."""
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._lock:
            if path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS usage ("
                "day TEXT, kind TEXT, name TEXT, seconds REAL NOT NULL DEFAULT 0, "
                "PRIMARY KEY(day, kind, name))"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS exclusions ("
                "kind TEXT, value TEXT, PRIMARY KEY(kind, value))"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS settings ("
                "key TEXT PRIMARY KEY, value TEXT)"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS apps (name TEXT PRIMARY KEY, path TEXT)"
            )
            self._conn.commit()

    def close(self) -> None:
        """Close the connection. Safe to call twice."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ---- usage -------------------------------------------------------------
    def add_usage(self, rows: list[tuple[str, str, str, float]]) -> None:
        """rows = [(day, kind, name, seconds), ...]. Adds seconds onto existing totals
        (upsert), all rows in ONE transaction. Ignores rows with seconds <= 0. Empty list: no-op.
        Raises ValueError for a kind not in KINDS (and writes nothing)."""
        if not rows:
            return
        with self._lock:
            for _day, kind, _name, _seconds in rows:
                if kind not in KINDS:
                    raise ValueError(f"unknown kind: {kind!r}")
            with self._conn:
                for day, kind, name, seconds in rows:
                    if seconds <= 0:
                        continue
                    self._conn.execute(
                        "INSERT INTO usage (day, kind, name, seconds) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(day, kind, name) "
                        "DO UPDATE SET seconds = seconds + excluded.seconds",
                        (day, kind, name, seconds),
                    )

    def totals(self, kind: str, day_from: str, day_to: str) -> list[tuple[str, float]]:
        """[(name, seconds)] summed over day_from..day_to inclusive, biggest first,
        ties by name ascending. Empty list if none."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT name, SUM(seconds) FROM usage "
                "WHERE kind = ? AND day >= ? AND day <= ? "
                "GROUP BY name "
                "ORDER BY SUM(seconds) DESC, name ASC",
                (kind, day_from, day_to),
            ).fetchall()
        return [(name, float(seconds)) for name, seconds in rows]

    def daily_totals(self, kind: str, day_from: str, day_to: str) -> dict[str, float]:
        """{day: total seconds} for days in range that have data (missing days absent)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT day, SUM(seconds) FROM usage "
                "WHERE kind = ? AND day >= ? AND day <= ? "
                "GROUP BY day",
                (kind, day_from, day_to),
            ).fetchall()
        return {day: float(seconds) for day, seconds in rows}

    def first_day(self) -> str | None:
        """Earliest day with any usage, or None."""
        with self._lock:
            row = self._conn.execute("SELECT MIN(day) FROM usage").fetchone()
        return row[0]

    # ---- exclusions --------------------------------------------------------
    def exclusions(self, kind: str) -> list[str]:
        """Sorted list of excluded values for kind."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT value FROM exclusions WHERE kind = ? ORDER BY value ASC",
                (kind,),
            ).fetchall()
        return [value for (value,) in rows]

    def add_exclusion(self, kind: str, value: str) -> None:
        """Store value.strip().lower(); duplicates and empty strings are silently ignored."""
        normalised = value.strip().lower()
        if not normalised:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO exclusions (kind, value) VALUES (?, ?)",
                (kind, normalised),
            )
            self._conn.commit()

    def remove_exclusion(self, kind: str, value: str) -> None:
        """Remove value (compared after strip().lower()). Missing value: no-op."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM exclusions WHERE kind = ? AND value = ?",
                (kind, value.strip().lower()),
            )
            self._conn.commit()

    # ---- settings ----------------------------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
        return row[0] if row is not None else default

    def set_setting(self, key: str, value: str) -> None:
        """Insert or replace."""
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
            self._conn.commit()

    # ---- app paths (icons) -------------------------------------------------
    def set_app_path(self, name: str, path: str) -> None:
        """Remember the exe path for an app name (insert or replace)."""
        with self._lock:
            self._conn.execute("INSERT OR REPLACE INTO apps (name, path) VALUES (?, ?)", (name, path))
            self._conn.commit()

    def app_path(self, name: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT path FROM apps WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None
