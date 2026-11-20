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
FLUSH_SECONDS = 30.0       # buffered seconds are written to the Store this often
DEFAULT_IDLE_SECONDS = 300  # setting key "idle_seconds"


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
        raise NotImplementedError

    # state the GUI reads (plain attributes):
    #   self.paused: bool
    #   self.current_app: str | None    (friendly name of what is being counted right now, else None)
    #   self.current_site: str | None   (domain being counted right now, else None)
    #   self.browser_names: set[str]     friendly names of browsers seen; loaded in __init__ from
    #                                    setting "browser_names" (names joined by "|", "" -> empty set)

    def reload_settings(self) -> None:
        """Re-read exclusions ('app' and 'site' sets, lower-case) and idle_seconds
        (int(store.get_setting('idle_seconds', '300'))) from the store."""
        raise NotImplementedError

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
        raise NotImplementedError

    def flush(self) -> None:
        """Write the buffer to store.add_usage in one call, then clear it. Thread-safe
        (holds self._lock). Empty buffer: no store call."""
        raise NotImplementedError

    def pending(self, kind: str, day: str) -> dict[str, float]:
        """Unflushed seconds per name for kind/day (the GUI adds these to stored totals)."""
        raise NotImplementedError

    def start(self) -> None:
        """Start a daemon thread that calls tick() every POLL_SECONDS until stop()."""
        raise NotImplementedError

    def stop(self) -> None:
        """Stop the thread (join with timeout 3 s) and flush()."""
        raise NotImplementedError
