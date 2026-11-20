"""Background tracker + tray icon: python -m screentime [--minimized]   (or Screentime.pyw)

The window is a separate process (screentime.ui) started on demand (D11), so this process
stays small. Starting a second time just opens the window.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading

import pystray
from PIL import Image, ImageDraw

from . import winapi
from .browser import get_browser_url
from .db import Store, default_db_path
from .tracker import Tracker

_MUTEX_NAME = "Local\\ScreentimeTracker.SingleInstance"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCENT = "#0A84FF"


def tray_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=15, fill=ACCENT)
    for i, h in enumerate((18, 34, 26)):  # three bars, like a usage chart
        x = 15 + i * 13
        d.rounded_rectangle((x, 48 - h, x + 8, 48), radius=4, fill="white")
    return img


def _pythonw() -> str:
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return w if os.path.exists(w) else exe


def open_window() -> None:
    """Start the window process (it focuses an existing window itself if one is open)."""
    ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY: let it take focus
    subprocess.Popen([_pythonw(), "-m", "screentime.ui"], cwd=ROOT,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main() -> int:
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.windll.kernel32.GetLastError() == 183:  # already running: just show the window
        open_window()
        return 0

    store = Store(default_db_path())
    tracker = Tracker(
        store,
        get_foreground=winapi.get_foreground,
        get_idle=winapi.effective_idle_seconds,
        get_url=get_browser_url,
        app_name=winapi.friendly_name,
    )
    tracker.start()

    def toggle_pause(*_):
        tracker.paused = not tracker.paused
        store.set_setting("paused", "1" if tracker.paused else "0")

    done = threading.Event()

    def quit_all(icon, *_):
        icon.stop()
        done.set()

    icon = pystray.Icon("Screentime", tray_image(), "Screentime", pystray.Menu(
        pystray.MenuItem("Open", lambda *_: open_window(), default=True),
        pystray.MenuItem("Pause tracking", toggle_pause, checked=lambda item: tracker.paused),
        pystray.MenuItem("Quit", quit_all),
    ))
    if "--minimized" not in sys.argv:
        open_window()
    try:
        icon.run()  # blocks until Quit
    finally:
        tracker.stop()
        store.close()
        ctypes.windll.kernel32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
