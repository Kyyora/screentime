"""Entry point: python -m screentime [--minimized]   (or double-click Screentime.pyw)"""
from __future__ import annotations

import ctypes
import os
import sys
from datetime import datetime

import pystray
import webview
from PIL import Image, ImageDraw

from . import winapi
from .api import Api
from .browser import get_browser_url
from .db import Store, default_db_path
from .icons import icon_data_url
from .tracker import Tracker

_MUTEX_NAME = "Local\\ScreentimeTracker.SingleInstance"
WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
ACCENT = "#0A84FF"


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def tray_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=15, fill=ACCENT)
    # three bars, like a usage chart
    for i, h in enumerate((18, 34, 26)):
        x = 15 + i * 13
        d.rounded_rectangle((x, 48 - h, x + 8, 48), radius=4, fill="white")
    return img


def make_window(api: Api, hidden: bool = False):
    return webview.create_window(
        "Screentime",
        url=os.path.join(WEB_DIR, "index.html"),
        js_api=api,
        width=400,
        height=740,
        min_size=(360, 560),
        hidden=hidden,
        background_color="#000000",
    )


def main() -> int:
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(
            None, "Screentime is already running.\nOpen it from the tray icon.", "Screentime", 0x40)
        return 0

    db_path = default_db_path()
    icon_dir = os.path.join(os.path.dirname(db_path), "icons")
    store = Store(db_path)
    tracker = Tracker(
        store,
        get_foreground=winapi.get_foreground,
        get_idle=winapi.effective_idle_seconds,
        get_url=get_browser_url,
        app_name=winapi.friendly_name,
    )
    tracker.start()
    api = Api(store, tracker, db_path, today=_today,
              icon_for=lambda p: icon_data_url(p, icon_dir),
              get_autostart=winapi.get_autostart, set_autostart=winapi.set_autostart)

    window = make_window(api, hidden="--minimized" in sys.argv)
    quitting = {"now": False}

    def on_closing():
        if quitting["now"]:
            return True
        window.hide()          # close button = hide to tray
        return False

    window.events.closing += on_closing

    def show(*_):
        window.show()
        window.restore()
        try:
            window.evaluate_js("window.onShown && window.onShown()")
        except Exception:
            pass

    def toggle_pause(*_):
        tracker.paused = not tracker.paused

    def quit_all(*_):
        quitting["now"] = True
        icon.stop()
        window.destroy()

    icon = pystray.Icon("Screentime", tray_image(), "Screentime", pystray.Menu(
        pystray.MenuItem("Open", show, default=True),
        pystray.MenuItem("Pause tracking", toggle_pause, checked=lambda item: tracker.paused),
        pystray.MenuItem("Quit", quit_all),
    ))
    icon.run_detached()

    try:
        webview.start(private_mode=False,
                      storage_path=os.path.join(os.path.dirname(db_path), "webview"))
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
