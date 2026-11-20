"""Demo of the web UI with sample data (no tracking, no real database).

python tools/demo_web.py [--page today|week|settings] [--empty] [--light] [--shot out.png]
--shot waits for the page to render, saves a screenshot of the window, then exits.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import random
import sys
import threading
import time
from ctypes import wintypes
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import webview  # noqa: E402

from screentime.api import Api  # noqa: E402
from screentime.db import Store  # noqa: E402
from screentime.icons import icon_data_url  # noqa: E402

TITLE = "Screentime Demo"
APPS = [  # name, exe path (for a real icon), minutes/day
    ("T3 Code", os.path.expandvars(r"%LOCALAPPDATA%\Programs\t3code\T3 Code (Nightly).exe"), 140),
    ("Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe", 95),
    ("Discord", os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe"), 40),
    ("Spotify", os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"), 30),
    ("Windows Explorer", r"C:\Windows\explorer.exe", 18),
    ("Polarhiveous", None, 25),
    ("mpv", None, 22),
    ("Firefox", r"C:\Program Files\Mozilla Firefox\firefox.exe", 12),
    ("Some Application With A Really Long Name Here", None, 6),
    ("Notepad", r"C:\Windows\notepad.exe", 4),
]
SITES = [("youtube.com", 50), ("x.com", 25), ("github.com", 15), ("chatgpt.com", 10),
         ("reddit.com", 8), ("docs.python.org", 5), ("mail.google.com", 3), ("example.com", 1)]


class FakeTracker:
    def __init__(self):
        self.paused = False
        self.current_app = "T3 Code"
        self.current_site = None
        self.browser_names = {"Google Chrome", "Firefox"}

    def pending(self, kind, day):
        return {}

    def reload_settings(self):
        pass


def seed(store: Store, today: date) -> None:
    rnd = random.Random(7)
    rows = []
    for back in range(30):
        d = (today - timedelta(days=back)).isoformat()
        if back == 9:
            continue  # a day with no data
        f = 0.45 if back == 0 else rnd.uniform(0.5, 1.4)
        for name, path, mins in APPS:
            rows.append((d, "app", name, mins * 60 * f * rnd.uniform(0.6, 1.3)))
        for name, mins in SITES:
            rows.append((d, "site", name, mins * 60 * f * rnd.uniform(0.6, 1.3)))
    store.add_usage(rows)
    for name, path, _ in APPS:
        if path and os.path.exists(path):
            store.set_app_path(name, path)
    store.add_exclusion("app", "keepass.exe")
    store.add_exclusion("site", "bank.example.com")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default="today", choices=["today", "week", "settings"])
    ap.add_argument("--empty", action="store_true")
    ap.add_argument("--light", action="store_true", help="force light theme (sets data-theme=light after load)")
    ap.add_argument("--shot")
    a = ap.parse_args()

    today = date.today()
    store = Store(":memory:")
    if not a.empty:
        seed(store, today)
    icon_dir = os.path.join(os.environ.get("TEMP", ROOT), "screentime-demo-icons")
    flag = {"on": False}
    api = Api(store, FakeTracker(), r"C:\Users\Demo\AppData\Local\Screentime\screentime.db",
              today=lambda: today.isoformat(), icon_for=lambda p: icon_data_url(p, icon_dir),
              get_autostart=lambda: flag["on"], set_autostart=lambda v: flag.update(on=v))
    url = os.path.join(ROOT, "web", "index.html").replace("\\", "/")
    win = webview.create_window(TITLE, url=f"file:///{url}#{a.page}", js_api=api,
                                width=400, height=740, min_size=(360, 560),
                                background_color="#000000")

    if a.light:  # a ?query does not survive file:// URLs in WebView2, so set the theme after load
        win.events.loaded += lambda: win.evaluate_js("document.documentElement.dataset.theme='light'")

    def shoot():
        time.sleep(3.0)
        u = ctypes.windll.user32
        h = u.FindWindowW(None, TITLE)
        u.SetForegroundWindow(h)
        time.sleep(0.7)
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        from PIL import ImageGrab
        os.makedirs(os.path.dirname(os.path.abspath(a.shot)), exist_ok=True)
        ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True).save(a.shot)
        win.destroy()

    if a.shot:
        threading.Thread(target=shoot, daemon=True).start()
    webview.start(private_mode=True)


if __name__ == "__main__":
    main()
