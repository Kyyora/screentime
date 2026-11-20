"""Run the Screentime window with in-memory demo data (never touches the real Store/Tracker).

    python tools/demo_gui.py --page Today
    python tools/demo_gui.py --page History --shot shots/history.png
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import ImageGrab

from screentime.gui import App

DB_PATH = r"C:\Users\Demo\AppData\Local\Screentime\screentime.db"

APPS = [
    ("Visual Studio Code", 9600),
    ("Google Chrome", 7200),
    ("Slack", 3600),
    ("Spotify", 2400),
    ("Windows Explorer", 1800),
    ("Microsoft Word", 3000),
    ("Microsoft Edge", 1500),
    ("Notepad", 900),
    ("Discord", 2000),
    ("Some Application With A Really Long Name Here", 4200),
]

SITES = [
    ("github.com", 3000),
    ("youtube.com", 2400),
    ("stackoverflow.com", 1500),
    ("docs.python.org", 1200),
    ("chatgpt.com", 1800),
    ("reddit.com", 900),
    ("news.ycombinator.com", 600),
    ("figma.com", 800),
]


class FakeStore:
    def __init__(self, empty: bool = False) -> None:
        self._usage: dict[tuple[str, str, str], float] = {}
        self._exclusions: dict[str, set[str]] = {"app": set(), "site": set()}
        self._settings: dict[str, str] = {"idle_seconds": "300"}
        self._today = datetime.now().strftime("%Y-%m-%d")
        if not empty:
            self._fill()

    def _fill(self) -> None:
        today = datetime.now().date()
        for offset in range(13, -1, -1):
            if offset == 7:  # one empty day in the middle of the two weeks
                continue
            day = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
            factor = 0.72 + ((offset * 3) % 7) * 0.09
            for name, base in APPS:
                self._usage[(day, "app", name)] = round(base * factor)
            for name, base in SITES:
                self._usage[(day, "site", name)] = round(base * factor * 0.85)

    def totals(self, kind: str, day_from: str, day_to: str) -> list[tuple[str, float]]:
        totals: dict[str, float] = {}
        for (day, row_kind, name), seconds in self._usage.items():
            if row_kind == kind and day_from <= day <= day_to:
                totals[name] = totals.get(name, 0.0) + seconds
        return sorted(totals.items(), key=lambda item: (-item[1], item[0]))

    def daily_totals(self, kind: str, day_from: str, day_to: str) -> dict[str, float]:
        totals: dict[str, float] = {}
        for (day, row_kind, _name), seconds in self._usage.items():
            if row_kind == kind and day_from <= day <= day_to:
                totals[day] = totals.get(day, 0.0) + seconds
        return totals

    def first_day(self) -> str | None:
        return min((day for day, _kind, _name in self._usage), default=None)

    def exclusions(self, kind: str) -> list[str]:
        return sorted(self._exclusions[kind])

    def add_exclusion(self, kind: str, value: str) -> None:
        value = value.strip().lower()
        if value:
            self._exclusions[kind].add(value)

    def remove_exclusion(self, kind: str, value: str) -> None:
        self._exclusions[kind].discard(value.strip().lower())

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        return self._settings.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        self._settings[key] = value


class FakeTracker:
    def __init__(self, pending: dict[tuple[str, str], dict[str, float]] | None = None) -> None:
        self.paused = False
        self.current_app = "Visual Studio Code"
        self.current_site = "github.com"
        self.browser_names = {"Google Chrome"}
        self._pending = pending or {}

    def reload_settings(self) -> None:
        pass

    def pending(self, kind: str, day: str) -> dict[str, float]:
        return dict(self._pending.get((kind, day), {}))


def main() -> int:
    parser = argparse.ArgumentParser(description="Screentime GUI demo with fake data")
    parser.add_argument("--page", choices=["Today", "History", "Settings"], default="Today")
    parser.add_argument("--shot", help="save a screenshot of the window to PATH and exit")
    parser.add_argument("--empty", action="store_true", help="use an empty fake store")
    args = parser.parse_args()

    today = datetime.now().strftime("%Y-%m-%d")
    pending = {} if args.empty else {
        ("app", today): {"Visual Studio Code": 85, "Slack": 20, "Google Chrome": 30},
        ("site", today): {"github.com": 40, "youtube.com": 15},
    }
    tracker = FakeTracker(pending)
    store = FakeStore(empty=args.empty)
    autostart = {"on": False}

    app = App(
        store,
        tracker,
        db_path=DB_PATH,
        browser_names=lambda: set(tracker.browser_names),
        get_autostart=lambda: autostart["on"],
        set_autostart=lambda value: autostart.update(on=bool(value)),
        today=lambda: datetime.now().strftime("%Y-%m-%d"),
    )
    app._show_page(args.page)

    if args.shot:
        def take_shot() -> None:
            app.attributes("-topmost", True)
            app.deiconify()
            app.lift()
            app.focus_force()
            app.update()
            app.update_idletasks()
            x = app.winfo_rootx()
            y = app.winfo_rooty()
            width = app.winfo_width()
            height = app.winfo_height()
            path = Path(args.shot)
            path.parent.mkdir(parents=True, exist_ok=True)
            image = ImageGrab.grab(bbox=(x, y, x + width, y + height))
            image.save(path)
            app.destroy()

        app.after(1500, take_shot)

    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
