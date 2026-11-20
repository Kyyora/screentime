"""Entry point: python -m screentime [--minimized]"""
from __future__ import annotations

import ctypes
import sys
from datetime import datetime

from PIL import Image, ImageDraw
import pystray

from . import winapi
from .browser import get_browser_url
from .db import Store, default_db_path
from .gui import ACCENT, App
from .tracker import Tracker

_MUTEX_NAME = "Local\\ScreentimeTracker.SingleInstance"


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _icon_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=14, fill=ACCENT)
    d.ellipse((14, 14, size - 15, size - 15), outline="white", width=5)
    d.line((32, 32, 32, 20), fill="white", width=5)
    d.line((32, 32, 41, 37), fill="white", width=5)
    return img


def main() -> int:
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(
            None, "Screentime is already running.\nOpen it from the tray icon.", "Screentime", 0x40)
        return 0

    db_path = default_db_path()
    store = Store(db_path)
    tracker = Tracker(
        store,
        get_foreground=winapi.get_foreground,
        get_idle=winapi.effective_idle_seconds,
        get_url=get_browser_url,
        app_name=winapi.friendly_name,
    )
    tracker.start()

    app = App(
        store,
        tracker,
        db_path=db_path,
        browser_names=lambda: set(tracker.browser_names),
        get_autostart=winapi.get_autostart,
        set_autostart=winapi.set_autostart,
        today=_today,
    )

    def show() -> None:
        app.deiconify()
        app.lift()
        app.focus_force()
        app.refresh()

    def quit_all() -> None:
        icon.stop()
        app.destroy()

    def toggle_pause() -> None:
        tracker.paused = not tracker.paused
        app.refresh()

    menu = pystray.Menu(
        pystray.MenuItem("Open", lambda: app.after(0, show), default=True),
        pystray.MenuItem("Pause tracking", lambda: app.after(0, toggle_pause),
                         checked=lambda item: tracker.paused),
        pystray.MenuItem("Quit", lambda: app.after(0, quit_all)),
    )
    icon = pystray.Icon("Screentime", _icon_image(), "Screentime", menu)
    icon.run_detached()

    app.protocol("WM_DELETE_WINDOW", app.withdraw)
    if "--minimized" in sys.argv:
        app.withdraw()
    try:
        app.mainloop()
    finally:
        tracker.stop()
        store.close()
        try:
            icon.stop()
        except Exception:
            pass
        ctypes.windll.kernel32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
