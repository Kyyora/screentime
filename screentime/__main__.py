"""Background tracker + tray icon: python -m screentime [--minimized]   (or Screentime.pyw / .exe)

The window is a separate process (same program with --window) started on demand (D11), so
this process stays small. Starting a second time just opens the window.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import threading

QUIT_EVENT = "Local\\Screentime.Quit."  # + paths.instance_tag(); set by the updater
UPDATE_EVERY = 12 * 3600


def tray_image():
    from PIL import Image, ImageDraw
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=15, fill="#0A84FF")
    for i, h in enumerate((18, 34, 26)):  # three bars, like a usage chart
        x = 15 + i * 13
        d.rounded_rectangle((x, 48 - h, x + 8, 48), radius=4, fill="white")
    return img


def open_window(page: str = "") -> None:
    """Start the window process (it focuses an existing window itself if one is open)."""
    from . import paths
    ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY: let it take focus
    args = ["--window"] + ([f"--page={page}"] if page else [])
    subprocess.Popen(paths.launch_args(*args), cwd=paths.APP_DIR,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main() -> int:
    if "--window" in sys.argv:
        from .ui import main as window_main
        return window_main()

    import pystray

    from . import paths, updater, winapi
    from .browser import get_browser_url
    from .db import Store, default_db_path
    from .tracker import Tracker

    k32 = ctypes.windll.kernel32
    tag = paths.instance_tag()
    mutex = k32.CreateMutexW(None, False, "Local\\ScreentimeTracker.SingleInstance." + tag)
    if k32.GetLastError() == 183:  # already running: just show the window
        open_window()
        return 0
    quit_event = k32.CreateEventW(None, True, False, QUIT_EVENT + tag)

    store = Store(default_db_path())
    tracker = Tracker(
        store,
        get_foreground=winapi.get_foreground,
        get_idle=winapi.effective_idle_seconds,
        get_url=get_browser_url,
        app_name=winapi.friendly_name,
    )
    tracker.start()
    if paths.mode() == "installed" and store.get_setting("autostart_default", "") != "1":
        try:  # installed copies start with Windows by default (switch in Settings)
            winapi.set_autostart(True)
        except OSError:
            pass
        store.set_setting("autostart_default", "1")

    def toggle_pause(*_):
        tracker.paused = not tracker.paused
        store.set_setting("paused", "1" if tracker.paused else "0")

    def quit_all(icon, *_):
        icon.stop()

    def update_text(_item=None) -> str:
        v = store.get_setting("update_latest", "") or ""
        return f"Update to {v}…" if v and updater.is_newer(v) else ""

    icon = pystray.Icon("Screentime", tray_image(), "Screentime", pystray.Menu(
        pystray.MenuItem("Open", lambda *_: open_window(), default=True),
        pystray.MenuItem(update_text, lambda *_: open_window("settings"),
                         visible=lambda item: bool(update_text())),
        pystray.MenuItem("Pause tracking", toggle_pause, checked=lambda item: tracker.paused),
        pystray.MenuItem("Quit", quit_all),
    ))

    stop = threading.Event()

    def watch_quit():  # the updater asks us to exit so it can replace the files
        while not stop.is_set():
            if k32.WaitForSingleObject(quit_event, 1000) == 0:
                icon.stop()
                return

    def auto_update_check():
        if stop.wait(20):
            return
        while True:
            if (store.get_setting("auto_update_check", "1") or "1") == "1":
                info = updater.check()
                if info.get("latest"):
                    store.set_setting("update_latest", info["latest"])
                    icon.update_menu()
            if stop.wait(UPDATE_EVERY):
                return

    threading.Thread(target=watch_quit, daemon=True).start()
    threading.Thread(target=auto_update_check, daemon=True).start()
    if "--minimized" not in sys.argv:
        open_window()
    try:
        icon.run()  # blocks until Quit
    finally:
        stop.set()
        tracker.stop()
        store.close()
        k32.CloseHandle(quit_event)
        k32.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
