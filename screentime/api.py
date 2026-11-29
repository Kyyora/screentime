"""The bridge the web UI calls (window.pywebview.api.<method>). Returns plain JSON-able data.

This file is the contract with web/app.js. Every public method returns dict/list/str/bool.
Durations are in seconds (floats); the UI formats them.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable

from . import paths, updater
from .browser import domain_from_url
from .db import Store
from .tracker import Tracker
from .version import __version__

IDLE_CHOICES = [["30 sec", 30], ["1 min", 60], ["2 min", 120], ["5 min", 300], ["10 min", 600]]
MAX_ROWS = 50


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _merge(stored: list[tuple[str, float]], pending: dict[str, float]) -> list[tuple[str, float]]:
    out: dict[str, float] = dict(stored)
    for k, v in pending.items():
        out[k] = out.get(k, 0.0) + v
    return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def day_label(day: str, today: str) -> str:
    """'Today', 'Yesterday', else 'Mon, Nov 6'."""
    d, t = _d(day), _d(today)
    if d == t:
        return "Today"
    if d == t - timedelta(days=1):
        return "Yesterday"
    return f"{d:%a}, {d:%b} {d.day}"


class Api:
    def __init__(self, store: Store, tracker: Tracker, db_path: str,
                 today: Callable[[], str], icon_for: Callable[[str | None], str],
                 get_autostart: Callable[[], bool], set_autostart: Callable[[bool], None],
                 updates=updater, on_quit: Callable[[], None] | None = None) -> None:
        self._store = store
        self._tracker = tracker
        self._db_path = db_path
        self._today = today
        self._icon_for = icon_for
        self._get_autostart = get_autostart
        self._set_autostart = set_autostart
        self._updates = updates          # module/object with check() and apply(info)
        self._on_quit = on_quit or (lambda: None)
        self._update_info: dict | None = None

    # ---- helpers -----------------------------------------------------------
    def _totals(self, kind: str, day_from: str, day_to: str) -> list[tuple[str, float]]:
        stored = self._store.totals(kind, day_from, day_to)
        today = self._today()
        pending = self._tracker.pending(kind, today) if day_from <= today <= day_to else {}
        return _merge(stored, pending)

    # ---- pages -------------------------------------------------------------
    def day(self, day: str | None = None) -> dict:
        """One day. {day, label, today, total, browsers, apps:[{name, seconds}],
        sites:[{name, seconds}], has_prev, has_next, paused, current_app, current_site}"""
        today = self._today()
        day = day or today
        apps = self._totals("app", day, day)
        sites = self._totals("site", day, day)
        browsers = set(self._tracker.browser_names)
        first = self._store.first_day() or today
        return {
            "day": day,
            "label": day_label(day, today),
            "today": today,
            "total": sum(s for _, s in apps),
            "browsers": sum(s for n, s in apps if n in browsers),
            "apps": [{"name": n, "seconds": s} for n, s in apps[:MAX_ROWS]],
            "sites": [{"name": n, "seconds": s} for n, s in sites[:MAX_ROWS]],
            "has_prev": day > first,
            "has_next": day < today,
            "paused": bool(self._tracker.paused),
            "current_app": self._tracker.current_app,
            "current_site": self._tracker.current_site,
        }

    def week(self, days: int = 7, end: str | None = None) -> dict:
        """`days` days ending at `end` (default today), oldest first.
        {days:[{day, letter, label, seconds}], total, average, max, apps:[top 8], sites:[top 8],
        range_label, has_prev, has_next}. has_prev = start > first_day; has_next = end < today. average = total / number of days in range on or after first_day (min 1)."""
        today = self._today()
        end_d = _d(end or today)
        start_d = end_d - timedelta(days=days - 1)
        start, end_s = start_d.isoformat(), end_d.isoformat()
        stored = self._store.daily_totals("app", start, end_s)
        pend = sum(self._tracker.pending("app", today).values()) if start <= today <= end_s else 0.0
        out = []
        for i in range(days):
            d = start_d + timedelta(days=i)
            k = d.isoformat()
            secs = stored.get(k, 0.0) + (pend if k == today else 0.0)
            out.append({"day": k, "letter": f"{d:%a}"[0], "label": day_label(k, today), "seconds": secs})
        total = sum(x["seconds"] for x in out)
        first = self._store.first_day() or today
        counted = [x for x in out if first <= x["day"] <= today] or out[-1:]
        return {
            "days": out,
            "total": total,
            "average": total / max(1, len(counted)),
            "max": max((x["seconds"] for x in out), default=0.0),
            "apps": [{"name": n, "seconds": s} for n, s in self._totals("app", start, end_s)[:8]],
            "sites": [{"name": n, "seconds": s} for n, s in self._totals("site", start, end_s)[:8]],
            "range_label": f"{start_d:%b} {start_d.day} – {end_d:%b} {end_d.day}",
            "end": end_s,
            "has_prev": start > first,
            "has_next": end_s < today,
        }

    def icon(self, name: str) -> str:
        """PNG data URL for an app name, or '' (UI then shows a letter avatar)."""
        return self._icon_for(self._store.app_path(name))

    # ---- settings ----------------------------------------------------------
    def settings(self) -> dict:
        raw = self._store.get_setting("idle_seconds", "30")
        try:
            idle = int(raw or 30)
        except ValueError:
            idle = 30
        return {
            "excluded_apps": self._store.exclusions("app"),
            "excluded_sites": self._store.exclusions("site"),
            "autostart": bool(self._get_autostart()),
            "paused": bool(self._tracker.paused),
            "idle_seconds": idle,
            "idle_choices": IDLE_CHOICES,
            "db_path": self._db_path,
        }

    def exclude(self, kind: str, value: str) -> dict:
        """Add an exclusion. Sites are normalised to a domain ('https://www.x.com/a' -> 'x.com').
        Returns settings()."""
        if kind == "site":
            value = domain_from_url(value) or value.strip().lower()
        if kind in ("app", "site"):
            self._store.add_exclusion(kind, value)
            self._tracker.reload_settings()
        return self.settings()

    def unexclude(self, kind: str, value: str) -> dict:
        self._store.remove_exclusion(kind, value)
        self._tracker.reload_settings()
        return self.settings()

    def set_paused(self, paused: bool) -> dict:
        self._tracker.paused = bool(paused)
        return self.settings()

    def set_autostart(self, enabled: bool) -> dict:
        self._set_autostart(bool(enabled))
        return self.settings()

    def set_idle(self, seconds: int) -> dict:
        self._store.set_setting("idle_seconds", str(int(seconds)))
        self._tracker.reload_settings()
        return self.settings()

    # ---- about / updates ----------------------------------------------------
    def about(self) -> dict:
        """{version, mode, auto_check, latest, available, can_apply, error}. No network."""
        latest = self._store.get_setting("update_latest", "") or None
        info = self._update_info or {}
        return {
            "version": __version__,
            "mode": paths.mode(),
            "auto_check": (self._store.get_setting("auto_update_check", "1") or "1") == "1",
            "latest": latest,
            "available": bool(latest and updater.is_newer(latest)),
            "can_apply": bool(info.get("can_apply")),
            "error": info.get("error"),
        }

    def set_auto_update(self, enabled: bool) -> dict:
        self._store.set_setting("auto_update_check", "1" if enabled else "0")
        return self.about()

    def check_update(self) -> dict:
        info = self._updates.check()
        self._update_info = info
        if info.get("latest"):
            self._store.set_setting("update_latest", info["latest"])
        return self.about()

    def apply_update(self) -> dict:
        """Download and start the update, then quit Screentime. {error: str|None}."""
        info = self._update_info
        if not info or not info.get("can_apply"):
            info = self._updates.check()
            self._update_info = info
        err = self._updates.apply(info)
        if err:
            return {"error": err}
        self._on_quit()
        return {"error": None}
