"""The window, in its own process: Screentime --window   (python -m screentime --window)

Started by the tray app when you click Open, and fully exits when closed, so the web engine
uses no memory while the window is not shown (D11). Reads/writes the same SQLite database;
the tracker writes every 10 s and re-reads settings every 10 s.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import paths, winapi
from .api import Api
from .db import Store, default_db_path
from .icons import icon_data_url

TITLE = "Screentime"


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


def quit_tracker() -> None:
    """Ask the tray/tracker process (same data folder) to exit."""
    from .__main__ import QUIT_EVENT
    k32 = ctypes.windll.kernel32
    h = k32.OpenEventW(0x0002, False, QUIT_EVENT + paths.instance_tag())  # EVENT_MODIFY_STATE
    if h:
        k32.SetEvent(h)
        k32.CloseHandle(h)


def main() -> int:
    import webview

    k32 = ctypes.windll.kernel32
    mutex = k32.CreateMutexW(None, False, "Local\\ScreentimeTracker.Window." + paths.instance_tag())
    if k32.GetLastError() == 183:
        focus_existing()
        return 0
    db_path = default_db_path()
    store = Store(db_path)
    icon_dir = os.path.join(os.path.dirname(db_path), "icons")

    def quit_everything():  # after an update has been started
        quit_tracker()

        def close():
            time.sleep(0.5)  # let the JS call return first
            for w in list(webview.windows):
                w.destroy()
        threading.Thread(target=close, daemon=True).start()

    api = Api(store, DbState(store), db_path,
              today=lambda: datetime.now().strftime("%Y-%m-%d"),
              icon_for=lambda p: icon_data_url(p, icon_dir),
              get_autostart=winapi.get_autostart, set_autostart=winapi.set_autostart,
              on_quit=quit_everything)
    page = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--page=")), "")
    url = Path(paths.WEB_DIR, "index.html").as_uri()
    webview.create_window(TITLE, url=url + (f"#{page}" if page else ""), js_api=api,
                          width=400, height=740, min_size=(360, 560), background_color="#000000")
    try:
        webview.start(private_mode=False, storage_path=os.path.join(paths.DATA_DIR, "webview"))
    finally:
        store.close()
        k32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
