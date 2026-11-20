"""The window, in its own process: python -m screentime.ui

Started by the tray app when you click Open, and fully exits when closed, so the web engine
uses no memory while the window is not shown (D11). Reads/writes the same SQLite database;
the tracker writes every 10 s and re-reads settings every 10 s.
"""
from __future__ import annotations

import ctypes
import os
import sys
from datetime import datetime

import webview

from . import winapi
from .api import Api
from .db import Store, default_db_path
from .icons import icon_data_url

TITLE = "Screentime"
WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
_MUTEX_NAME = "Local\\ScreentimeTracker.Window"


class DbState:
    """Stands in for the Tracker inside the window process: state lives in the database."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self.current_app = None
        self.current_site = None

    @property
    def paused(self) -> bool:
        return self._store.get_setting("paused", "0") == "1"

    @paused.setter
    def paused(self, value: bool) -> None:
        self._store.set_setting("paused", "1" if value else "0")

    @property
    def browser_names(self) -> set[str]:
        return {n for n in (self._store.get_setting("browser_names", "") or "").split("|") if n}

    def pending(self, kind: str, day: str) -> dict[str, float]:
        return {}

    def reload_settings(self) -> None:
        pass  # the tracker process re-reads settings itself every 10 s


def focus_existing() -> bool:
    """Bring an already open window to the front. True if there was one."""
    u = ctypes.windll.user32
    h = u.FindWindowW(None, TITLE)
    if not h:
        return False
    u.ShowWindow(h, 9)  # SW_RESTORE
    u.SetForegroundWindow(h)
    return True


def main() -> int:
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:
        focus_existing()
        return 0
    db_path = default_db_path()
    store = Store(db_path)
    icon_dir = os.path.join(os.path.dirname(db_path), "icons")
    api = Api(store, DbState(store), db_path,
              today=lambda: datetime.now().strftime("%Y-%m-%d"),
              icon_for=lambda p: icon_data_url(p, icon_dir),
              get_autostart=winapi.get_autostart, set_autostart=winapi.set_autostart)
    webview.create_window(TITLE, url=os.path.join(WEB_DIR, "index.html"), js_api=api,
                          width=400, height=740, min_size=(360, 560), background_color="#000000")
    try:
        webview.start(private_mode=False,
                      storage_path=os.path.join(os.path.dirname(db_path), "webview"))
    finally:
        store.close()
        ctypes.windll.kernel32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
