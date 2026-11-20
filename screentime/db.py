"""SQLite storage. One Store is shared by the tracker thread and the GUI thread.

Schema (create if missing, in __init__):
    usage(day TEXT, kind TEXT, name TEXT, seconds REAL NOT NULL DEFAULT 0,
          PRIMARY KEY(day, kind, name))
        day  = 'YYYY-MM-DD' local date, kind = 'app' or 'site'
    exclusions(kind TEXT, value TEXT, PRIMARY KEY(kind, value))
        kind = 'app' or 'site'; value stored lower-case and stripped
    settings(key TEXT PRIMARY KEY, value TEXT)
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
        raise NotImplementedError

    def close(self) -> None:
        """Close the connection. Safe to call twice."""
        raise NotImplementedError

    # ---- usage -------------------------------------------------------------
    def add_usage(self, rows: list[tuple[str, str, str, float]]) -> None:
        """rows = [(day, kind, name, seconds), ...]. Adds seconds onto existing totals
        (upsert), all rows in ONE transaction. Ignores rows with seconds <= 0. Empty list: no-op.
        Raises ValueError for a kind not in KINDS (and writes nothing)."""
        raise NotImplementedError

    def totals(self, kind: str, day_from: str, day_to: str) -> list[tuple[str, float]]:
        """[(name, seconds)] summed over day_from..day_to inclusive, biggest first,
        ties by name ascending. Empty list if none."""
        raise NotImplementedError

    def daily_totals(self, kind: str, day_from: str, day_to: str) -> dict[str, float]:
        """{day: total seconds} for days in range that have data (missing days absent)."""
        raise NotImplementedError

    def first_day(self) -> str | None:
        """Earliest day with any usage, or None."""
        raise NotImplementedError

    # ---- exclusions --------------------------------------------------------
    def exclusions(self, kind: str) -> list[str]:
        """Sorted list of excluded values for kind."""
        raise NotImplementedError

    def add_exclusion(self, kind: str, value: str) -> None:
        """Store value.strip().lower(); duplicates and empty strings are silently ignored."""
        raise NotImplementedError

    def remove_exclusion(self, kind: str, value: str) -> None:
        """Remove value (compared after strip().lower()). Missing value: no-op."""
        raise NotImplementedError

    # ---- settings ----------------------------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        raise NotImplementedError

    def set_setting(self, key: str, value: str) -> None:
        """Insert or replace."""
        raise NotImplementedError
