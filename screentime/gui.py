"""Compact customtkinter window: Today (per day), History (chart), Settings (exclusions).

Talks only to Store and Tracker. Never touches Win32 directly (except via callbacks given).

LAYOUT (exact values; dark theme only: ctk.set_appearance_mode("dark"))
  Window: title "Screentime", size 420x640, minsize 380x520, fg_color BG.
  Top: CTkSegmentedButton with values ["Today", "History", "Settings"], full width,
       padx 16, pady (16, 8), height 32, font (FONT, 13). Switches which page frame is packed.
  Each page is a CTkFrame (fg_color "transparent") packed fill="both", expand=True, padx 16, pady (0, 16).

COLOURS / FONTS (module constants below; use only these)
  Cards: CTkFrame fg_color CARD, corner_radius 12. Inner padding 14.
  Primary text TEXT, secondary MUTED, accent ACCENT. Bars: track TRACK, fill ACCENT
  (site rows use ACCENT2). Fonts: FONT family, sizes: big number 30 bold, section 13 bold,
  row 12, small 11.

TODAY PAGE (top to bottom)
  1. Date row: "<" button (width 28, height 28), centered date label (FONT 13 bold;
     "Today" / "Yesterday" / e.g. "Mon, Nov 16"), ">" button. ">" is disabled on today;
     "<" disabled on the store's first_day() (or today if None).
  2. Summary card: big total app time for the day (format_duration) in TEXT 30 bold;
     under it in MUTED 11: "Browsers <dur>  ·  Top <app name>"  (omit parts that are empty).
     When tracker.paused: append "  ·  Paused" in WARN colour text.
  3. CTkSegmentedButton ["Apps", "Websites"], height 28, full width, pady 10.
  4. CTkScrollableFrame (fg_color "transparent") with one row per item, max 50 rows:
       row = frame height 40: name label (TEXT 12, left, truncated to 32 chars with "…"),
       duration label (MUTED 12, right), and under them a CTkProgressBar height 4,
       progress = seconds / largest seconds, progress_color ACCENT (Apps) / ACCENT2 (Websites).
     Right-click on a row: tk.Menu with one item "Exclude <name>" -> store.add_exclusion(kind, name),
       tracker.reload_settings(), refresh.
     Empty state: a MUTED 12 label "Nothing tracked yet" centered, pady 30.
  Data for a day = store.totals(kind, day, day) merged with tracker.pending(kind, day)
  (sum by name), re-sorted biggest first. Same merge for the summary.
  "Browsers" total = sum of app seconds whose name is in browser_names() (callable given to App).

HISTORY PAGE
  1. CTkSegmentedButton ["7 days", "30 days"], height 28.
  2. Card with a tk.Canvas (bg CARD, highlightthickness 0, height 180) bar chart of
     daily app totals for the range, oldest left, today right; missing days = 0 height.
     Bars: ACCENT, today's bar ACCENT2; bar gap 4 px; rounded not required. Day labels under
     bars in MUTED (FONT 9): weekday letter for 7 days ("M","T",...), day-of-month every 5th
     bar for 30 days. A dashed MUTED horizontal line at the average with "avg <dur>" text at
     its right end. Redraw on <Configure>. Clicking a bar opens that day on the Today page.
  3. Summary line (MUTED 11): "Total <dur>  ·  Daily avg <dur>" (avg over days in range
     up to today, including zero days, but not days before first_day()).
  4. "Top apps" section label (TEXT 13 bold) and up to 8 rows like the Today rows for
     store.totals('app', from, to); then "Top websites" the same with 'site' (ACCENT2).
     Whole page body is one CTkScrollableFrame so it fits a short window.

SETTINGS PAGE
  1. "Excluded apps" section (TEXT 13 bold, MUTED 11 hint below: "Matched by name or .exe,
     e.g. Spotify or spotify.exe"). Row: CTkEntry (placeholder "App name or exe", height 30)
     + "Add" CTkButton (width 64, height 30, fg ACCENT). Enter key also adds.
     List of current values, each a row: value label + small "✕" button (width 28,
     fg_color "transparent", hover_color TRACK) -> remove_exclusion.
     Empty: MUTED 11 "No excluded apps".
  2. "Excluded websites" — same, placeholder "example.com" (subdomains included).
     Value passed through domain_from_url(value) or value.strip().lower() before adding.
  3. "General" section: CTkSwitch "Start with Windows" bound to get_autostart/set_autostart;
     CTkSwitch "Pause tracking" bound to tracker.paused;
     "Count as idle after" CTkOptionMenu values ["1 min","2 min","5 min","10 min","15 min"]
     -> store.set_setting("idle_seconds", str(minutes*60)); tracker.reload_settings().
  4. MUTED 11 label at the bottom: "Data: <db path>".
  After any change: tracker.reload_settings() and refresh the lists.

REFRESH
  The visible page refreshes every 5000 ms via self.after (Today and History only), and on
  page switch. Settings page refreshes only on change. Refresh must not rebuild the
  segmented buttons; it rebuilds only list rows / canvas.
"""
from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from .db import Store
from .tracker import Tracker

FONT = "Segoe UI"
BG = "#111318"
CARD = "#1a1d24"
TRACK = "#262a33"
TEXT = "#e8eaf0"
MUTED = "#8b919e"
ACCENT = "#6c8cff"
ACCENT2 = "#3ecf9a"
WARN = "#f0b44c"


def format_duration(seconds: float) -> str:
    """0 -> '0m'; 59 -> '0m'; 61 -> '1m'; 3600 -> '1h 0m'; 3725 -> '1h 2m'; 90061 -> '25h 1m'.
    Floor to whole minutes. Negative treated as 0."""
    raise NotImplementedError


def day_label(day: str, today: str) -> str:
    """'Today' if day == today, 'Yesterday' if one day before, else e.g. 'Mon, Nov 16'
    (strftime '%a, %b %d' with leading zero of the day removed: 'Mon, Nov 6')."""
    raise NotImplementedError


def merge_totals(stored: list[tuple[str, float]], pending: dict[str, float]) -> list[tuple[str, float]]:
    """Sum by name, biggest first, ties by name ascending."""
    raise NotImplementedError


class App(ctk.CTk):
    def __init__(
        self,
        store: Store,
        tracker: Tracker,
        db_path: str,
        browser_names: Callable[[], set[str]],
        get_autostart: Callable[[], bool],
        set_autostart: Callable[[bool], None],
        today: Callable[[], str],
    ) -> None:
        """Build the window as specified above. Does not call mainloop()."""
        raise NotImplementedError

    def show_day(self, day: str) -> None:
        """Switch to the Today page showing day (used by History bar clicks)."""
        raise NotImplementedError

    def refresh(self) -> None:
        """Re-render the visible page from store + tracker.pending."""
        raise NotImplementedError
