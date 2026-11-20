"""Polls the foreground window once a second and records time per app and per website.

All OS access is injected so the logic is testable without Windows UI.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Callable

from .browser import domain_from_url, is_browser
from .db import Store
from .winapi import Foreground

POLL_SECONDS = 1.0
MAX_GAP_SECONDS = 5.0      # a gap bigger than this between ticks (sleep, hang) is not counted
FLUSH_SECONDS = 10.0       # buffer is written to the Store, and settings re-read, this often
                           # (the window runs in its own process and reads the database)
DEFAULT_IDLE_SECONDS = 30   # setting key "idle_seconds" (D8)


class Tracker:
    def __init__(
        self,
        store: Store,
        get_foreground: Callable[[], Foreground | None],
        get_idle: Callable[[], float],
        get_url: Callable[[int, str], str | None],
        app_name: Callable[[str, str], str],
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], str] = lambda: datetime.now().strftime("%Y-%m-%d"),
    ) -> None:
        """Stores the callables. Loads exclusions and idle threshold from the store
        (reload_settings). paused=False. No thread started here."""
        self._store = store
        self._get_foreground = get_foreground
        self._get_idle = get_idle
        self._get_url = get_url
        self._app_name = app_name
        self._clock = clock
        self._today = today

        self.paused = False
        self.current_app: str | None = None
        self.current_site: str | None = None
        raw_names = store.get_setting("browser_names", "") or ""
        self.browser_names: set[str] = {n for n in raw_names.split("|") if n}

        self._lock = threading.Lock()
        self._buffer: dict[tuple[str, str, str], float] = {}
        self._last_tick: float | None = None
        self._last_flush = clock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._paths_saved: set[str] = set()   # app names whose exe path was stored this run

        self.reload_settings()

    # state the GUI reads (plain attributes):
    #   self.paused: bool
    #   self.current_app: str | None    (friendly name of what is being counted right now, else None)
    #   self.current_site: str | None   (domain being counted right now, else None)
    #   self.browser_names: set[str]     friendly names of browsers seen; loaded in __init__ from
    #                                    setting "browser_names" (names joined by "|", "" -> empty set)

    def reload_settings(self) -> None:
        """Re-read exclusions ('app' and 'site' sets, lower-case) and idle_seconds
        (int(store.get_setting('idle_seconds', str(DEFAULT_IDLE_SECONDS)))) from the store."""
        self._app_exclusions = {
            value.strip().lower()
            for value in self._store.exclusions("app")
            if value.strip()
        }
        self._site_exclusions = {
            value.strip().lower()
            for value in self._store.exclusions("site")
            if value.strip()
        }
        idle = self._store.get_setting("idle_seconds", str(DEFAULT_IDLE_SECONDS))
        self._idle_seconds = int(idle if idle is not None else DEFAULT_IDLE_SECONDS)
        paused = self._store.get_setting("paused")
        if paused is not None:            # setting "paused" = "1"/"0", written by window or tray
            self.paused = paused == "1"


    def tick(self) -> None:
        """One poll. Rules, in order:
        1. now = clock(); dt = now - last tick time (first tick: dt = 0); remember now.
        2. If dt <= 0 or dt > MAX_GAP_SECONDS: count nothing this tick.
        3. If paused, or get_idle() >= idle threshold, or get_foreground() is None: count nothing.
        4. name = app_name(fg.exe, fg.path). If name.lower() or fg.exe (lower) is in the app
           exclusions: count nothing.
        5. If is_browser(fg.exe): first, if name not in self.browser_names, add it and save
           store.set_setting("browser_names", "|".join(sorted(self.browser_names))).
           Then domain = domain_from_url(get_url(fg.hwnd, fg.exe) or ""). If domain is in the
           site exclusions (exact, or domain ends with "." + excluded value): count nothing
           at all (not the app either). Non-browsers: domain = None, get_url is not called.
        6. Add dt to buffer[(today(), 'app', name)], and if domain is not None
           also to buffer[(today(), 'site', domain)].
        7. Set current_app/current_site to what was counted (None when nothing was counted).
        8. If now - last flush time >= FLUSH_SECONDS: flush().
        Must never raise: any exception from the injected callables means count nothing."""
        try:
            now = self._clock()
            previous = self._last_tick
            self._last_tick = now
            dt = 0.0 if previous is None else now - previous
            self.current_app = None
            self.current_site = None

            if (
                dt > 0
                and dt <= MAX_GAP_SECONDS
                and not self.paused
                and self._get_idle() < self._idle_seconds
            ):
                fg = self._get_foreground()
                if fg is not None:
                    name = self._app_name(fg.exe, fg.path)
                    if (
                        name.lower() not in self._app_exclusions
                        and fg.exe.lower() not in self._app_exclusions
                    ):
                        domain = None
                        excluded_site = False
                        if is_browser(fg.exe):
                            if name not in self.browser_names:
                                self.browser_names.add(name)
                                self._store.set_setting(
                                    "browser_names",
                                    "|".join(sorted(self.browser_names)),
                                )
                            domain = domain_from_url(self._get_url(fg.hwnd, fg.exe) or "")
                            if domain is not None and any(
                                domain == value or domain.endswith("." + value)
                                for value in self._site_exclusions
                            ):
                                excluded_site = True
                        if not excluded_site:
                            if name not in self._paths_saved:
                                self._paths_saved.add(name)
                                if fg.path and not fg.path.startswith("script:"):
                                    self._store.set_app_path(name, fg.path)
                            day = self._today()
                            with self._lock:
                                app_key = (day, "app", name)
                                self._buffer[app_key] = self._buffer.get(app_key, 0.0) + dt
                                if domain is not None:
                                    site_key = (day, "site", domain)
                                    self._buffer[site_key] = (
                                        self._buffer.get(site_key, 0.0) + dt
                                    )
                            self.current_app = name
                            self.current_site = domain

            if now - self._last_flush >= FLUSH_SECONDS:
                self._last_flush = now
                self.flush()
                self.reload_settings()   # picks up changes made in the window process
        except Exception:
            self.current_app = None
            self.current_site = None

    def flush(self) -> None:
        """Write the buffer to store.add_usage in one call, then clear it. Thread-safe
        (holds self._lock). Empty buffer: no store call."""
        with self._lock:
            if not self._buffer:
                return
            rows = [
                (day, kind, name, seconds)
                for (day, kind, name), seconds in self._buffer.items()
            ]
            self._store.add_usage(rows)
            self._buffer.clear()
            self._last_flush = self._clock()

    def pending(self, kind: str, day: str) -> dict[str, float]:
        """Unflushed seconds per name for kind/day (the GUI adds these to stored totals)."""
        with self._lock:
            return {
                name: seconds
                for (d, k, name), seconds in self._buffer.items()
                if d == day and k == kind
            }

    def start(self) -> None:
        """Start a daemon thread that calls tick() every POLL_SECONDS until stop()."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name="screentime-tracker",
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread (join with timeout 3 s) and flush()."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
        self.flush()

    def _run(self) -> None:
        while not self._stop_event.wait(POLL_SECONDS):
            self.tick()
