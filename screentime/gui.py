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
     "Count as idle after" CTkOptionMenu values ["30 sec","1 min","2 min","5 min","10 min"]
     -> store.set_setting("idle_seconds", str(seconds)); tracker.reload_settings(). (D8)
  4. MUTED 11 label at the bottom: "Data: <db path>".
  After any change: tracker.reload_settings() and refresh the lists.

REFRESH
  The visible page refreshes every 5000 ms via self.after (Today and History only), and on
  page switch. Settings page refreshes only on change. Refresh must not rebuild the
  segmented buttons; it rebuilds only list rows / canvas.
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime, timedelta
from typing import Callable

import customtkinter as ctk

from .browser import domain_from_url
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

_PAGES = ("Today", "History", "Settings")
_IDLE_CHOICES = {"30 sec": 30, "1 min": 60, "2 min": 120, "5 min": 300, "10 min": 600}
_IDLE_OPTIONS = tuple(_IDLE_CHOICES)


def format_duration(seconds: float) -> str:
    """0 -> '0m'; 59 -> '0m'; 61 -> '1m'; 3600 -> '1h 0m'; 3725 -> '1h 2m'; 90061 -> '25h 1m'.
    Floor to whole minutes. Negative treated as 0."""
    minutes = int(max(0.0, seconds) // 60)
    if minutes < 60:
        return f"{minutes}m"
    return f"{minutes // 60}h {minutes % 60}m"


def day_label(day: str, today: str) -> str:
    """'Today' if day == today, 'Yesterday' if one day before, else e.g. 'Mon, Nov 16'
    (strftime '%a, %b %d' with leading zero of the day removed: 'Mon, Nov 6')."""
    if day == today:
        return "Today"
    d = datetime.strptime(day, "%Y-%m-%d")
    t = datetime.strptime(today, "%Y-%m-%d")
    if (t - d).days == 1:
        return "Yesterday"
    return f"{d:%a, %b} {d.day}"


def merge_totals(stored: list[tuple[str, float]], pending: dict[str, float]) -> list[tuple[str, float]]:
    """Sum by name, biggest first, ties by name ascending."""
    merged: dict[str, float] = {}
    for name, seconds in stored:
        merged[name] = merged.get(name, 0.0) + seconds
    for name, seconds in pending.items():
        merged[name] = merged.get(name, 0.0) + seconds
    return sorted(merged.items(), key=lambda item: (-item[1], item[0]))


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
        ctk.set_appearance_mode("dark")
        super().__init__()
        self.title("Screentime")
        self.geometry("420x640")
        self.minsize(380, 520)
        self.configure(fg_color=BG)

        self._store = store
        self._tracker = tracker
        self._db_path = db_path
        self._browser_names = browser_names
        self._get_autostart = get_autostart
        self._set_autostart = set_autostart
        self._today_fn = today

        self._page = "Today"
        self._selected_day = today()
        self._kind = "app"
        self._range_days = 7
        self._history_days: list[str] = []
        self._history_values: list[float] = []
        self._history_avg = 0.0
        self._after_id: str | None = None

        self._tabs = ctk.CTkSegmentedButton(
            self,
            values=list(_PAGES),
            height=32,
            font=(FONT, 13),
            fg_color=TRACK,
            selected_color=ACCENT,
            selected_hover_color=ACCENT,
            unselected_color=TRACK,
            unselected_hover_color=CARD,
            text_color=TEXT,
            command=self._show_page,
        )
        self._tabs.pack(fill="x", padx=16, pady=(16, 8))

        self._pages: dict[str, ctk.CTkFrame] = {
            name: ctk.CTkFrame(self, fg_color="transparent") for name in _PAGES
        }
        self._build_today(self._pages["Today"])
        self._build_history(self._pages["History"])
        self._build_settings(self._pages["Settings"])

        self._show_page("Today")
        self._after_id = self.after(5000, self._on_refresh_timer)

    def show_day(self, day: str) -> None:
        """Switch to the Today page showing day (used by History bar clicks)."""
        self._selected_day = day
        self._show_page("Today")

    def refresh(self) -> None:
        """Re-render the visible page from store + tracker.pending."""
        if self._page == "Today":
            self._render_today()
        elif self._page == "History":
            self._render_history()
        else:
            self._render_settings()

    def destroy(self) -> None:
        """Cancel the refresh timer before destroying the window."""
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        super().destroy()

    # ---- page switching ----------------------------------------------------
    def _show_page(self, name: str) -> None:
        if name not in self._pages:
            return
        self._page = name
        for page_name, frame in self._pages.items():
            if page_name == name:
                frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
            else:
                frame.pack_forget()
        self._tabs.set(name)
        self.refresh()

    def _on_refresh_timer(self) -> None:
        self._after_id = None
        if self._page in ("Today", "History"):
            self.refresh()
        self._after_id = self.after(5000, self._on_refresh_timer)

    # ---- building: Today ---------------------------------------------------
    def _build_today(self, page: ctk.CTkFrame) -> None:
        date_row = ctk.CTkFrame(page, fg_color="transparent", height=28)
        date_row.pack(fill="x")
        date_row.grid_columnconfigure(1, weight=1)

        self._prev_btn = ctk.CTkButton(
            date_row,
            text="<",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=TRACK,
            text_color=TEXT,
            font=(FONT, 13),
            command=self._prev_day,
        )
        self._prev_btn.grid(row=0, column=0)

        self._date_label = ctk.CTkLabel(
            date_row,
            text="",
            font=(FONT, 13, "bold"),
            text_color=TEXT,
        )
        self._date_label.grid(row=0, column=1, sticky="nsew")

        self._next_btn = ctk.CTkButton(
            date_row,
            text=">",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=TRACK,
            text_color=TEXT,
            font=(FONT, 13),
            command=self._next_day,
        )
        self._next_btn.grid(row=0, column=2)

        card = ctk.CTkFrame(page, fg_color=CARD, corner_radius=12, height=1)
        card.pack(fill="x", pady=(8, 0))

        self._total_label = ctk.CTkLabel(
            card,
            text="0m",
            height=42,
            font=(FONT, 30, "bold"),
            text_color=TEXT,
            anchor="w",
        )
        self._total_label.pack(fill="x", padx=14, pady=(14, 0))

        info = ctk.CTkFrame(card, fg_color="transparent", height=1)
        info.pack(fill="x", padx=14, pady=(0, 14))

        self._summary_text = ctk.CTkLabel(
            info,
            text="",
            height=16,
            font=(FONT, 11),
            text_color=MUTED,
            anchor="w",
            wraplength=280,
        )
        self._summary_text.pack(side="left")

        self._paused_label = ctk.CTkLabel(
            info,
            text="  ·  Paused",
            height=16,
            font=(FONT, 11),
            text_color=WARN,
            anchor="w",
        )

        self._kind_tabs = ctk.CTkSegmentedButton(
            page,
            values=["Apps", "Websites"],
            height=28,
            font=(FONT, 13),
            fg_color=TRACK,
            selected_color=ACCENT,
            selected_hover_color=ACCENT,
            unselected_color=TRACK,
            unselected_hover_color=CARD,
            text_color=TEXT,
            command=self._on_kind_change,
        )
        self._kind_tabs.pack(fill="x", pady=10)
        self._kind_tabs.set("Apps")

        self._today_rows = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_fg_color="transparent",
            scrollbar_button_color=TRACK,
            scrollbar_button_hover_color=MUTED,
        )
        self._today_rows.pack(fill="both", expand=True)

    # ---- building: History -------------------------------------------------
    def _build_history(self, page: ctk.CTkFrame) -> None:
        self._range_tabs = ctk.CTkSegmentedButton(
            page,
            values=["7 days", "30 days"],
            height=28,
            font=(FONT, 13),
            fg_color=TRACK,
            selected_color=ACCENT,
            selected_hover_color=ACCENT,
            unselected_color=TRACK,
            unselected_hover_color=CARD,
            text_color=TEXT,
            command=self._on_range_change,
        )
        self._range_tabs.pack(fill="x", pady=(0, 10))
        self._range_tabs.set("7 days")

        body = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_fg_color="transparent",
            scrollbar_button_color=TRACK,
            scrollbar_button_hover_color=MUTED,
        )
        body.pack(fill="both", expand=True)

        card = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12, height=1)
        card.pack(fill="x", pady=(0, 8))

        self._chart = tk.Canvas(card, bg=CARD, highlightthickness=0, height=180)
        self._chart.pack(fill="x", padx=14, pady=14)
        self._chart.bind("<Configure>", lambda event: self._draw_chart())
        self._chart.bind("<Button-1>", self._on_chart_click)

        self._history_summary = ctk.CTkLabel(
            body,
            text="",
            height=16,
            font=(FONT, 11),
            text_color=MUTED,
            anchor="w",
        )
        self._history_summary.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            body,
            text="Top apps",
            height=24,
            font=(FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        self._top_apps_list = ctk.CTkFrame(body, fg_color="transparent", height=1)
        self._top_apps_list.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            body,
            text="Top websites",
            height=24,
            font=(FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        self._top_sites_list = ctk.CTkFrame(body, fg_color="transparent", height=1)
        self._top_sites_list.pack(fill="x")

    # ---- building: Settings ------------------------------------------------
    def _build_settings(self, page: ctk.CTkFrame) -> None:
        footer = ctk.CTkLabel(
            page,
            text=f"Data: {self._db_path}",
            height=18,
            font=(FONT, 11),
            text_color=MUTED,
            anchor="w",
        )
        footer.pack(side="bottom", fill="x", pady=(8, 0))

        body = ctk.CTkScrollableFrame(
            page,
            fg_color="transparent",
            scrollbar_fg_color="transparent",
            scrollbar_button_color=TRACK,
            scrollbar_button_hover_color=MUTED,
        )
        body.pack(fill="both", expand=True)

        apps_card = self._section_card(body)
        ctk.CTkLabel(
            apps_card,
            text="Excluded apps",
            font=(FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 0))
        ctk.CTkLabel(
            apps_card,
            text="Matched by name or .exe, e.g. Spotify or spotify.exe",
            height=32,
            font=(FONT, 11),
            text_color=MUTED,
            anchor="w",
            justify="left",
            wraplength=340,
        ).pack(fill="x", padx=14, pady=(2, 8))

        apps_input = ctk.CTkFrame(apps_card, fg_color="transparent", height=30)
        apps_input.pack(fill="x", padx=14, pady=(0, 8))
        apps_input.grid_columnconfigure(0, weight=1)

        self._app_entry = ctk.CTkEntry(
            apps_input,
            placeholder_text="App name or exe",
            height=30,
            font=(FONT, 12),
            fg_color=TRACK,
            border_color=TRACK,
            text_color=TEXT,
            placeholder_text_color=MUTED,
        )
        self._app_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._app_entry.bind("<Return>", lambda event: self._add_app())

        ctk.CTkButton(
            apps_input,
            text="Add",
            width=64,
            height=30,
            fg_color=ACCENT,
            hover_color=ACCENT,
            text_color=TEXT,
            font=(FONT, 12),
            command=self._add_app,
        ).grid(row=0, column=1)

        self._app_excl_list = ctk.CTkFrame(apps_card, fg_color="transparent", height=1)
        self._app_excl_list.pack(fill="x", padx=14, pady=(0, 14))

        sites_card = self._section_card(body)
        ctk.CTkLabel(
            sites_card,
            text="Excluded websites",
            font=(FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 8))

        sites_input = ctk.CTkFrame(sites_card, fg_color="transparent", height=30)
        sites_input.pack(fill="x", padx=14, pady=(0, 8))
        sites_input.grid_columnconfigure(0, weight=1)

        self._site_entry = ctk.CTkEntry(
            sites_input,
            placeholder_text="example.com",
            height=30,
            font=(FONT, 12),
            fg_color=TRACK,
            border_color=TRACK,
            text_color=TEXT,
            placeholder_text_color=MUTED,
        )
        self._site_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._site_entry.bind("<Return>", lambda event: self._add_site())

        ctk.CTkButton(
            sites_input,
            text="Add",
            width=64,
            height=30,
            fg_color=ACCENT,
            hover_color=ACCENT,
            text_color=TEXT,
            font=(FONT, 12),
            command=self._add_site,
        ).grid(row=0, column=1)

        self._site_excl_list = ctk.CTkFrame(sites_card, fg_color="transparent", height=1)
        self._site_excl_list.pack(fill="x", padx=14, pady=(0, 14))

        general_card = self._section_card(body)
        ctk.CTkLabel(
            general_card,
            text="General",
            font=(FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 0))

        self._autostart_switch = ctk.CTkSwitch(
            general_card,
            text="Start with Windows",
            font=(FONT, 12),
            text_color=TEXT,
            fg_color=TRACK,
            progress_color=ACCENT,
            command=self._toggle_autostart,
        )
        self._autostart_switch.pack(fill="x", padx=14, pady=(10, 0))

        self._pause_switch = ctk.CTkSwitch(
            general_card,
            text="Pause tracking",
            font=(FONT, 12),
            text_color=TEXT,
            fg_color=TRACK,
            progress_color=ACCENT,
            command=self._toggle_pause,
        )
        self._pause_switch.pack(fill="x", padx=14, pady=(10, 0))

        idle_row = ctk.CTkFrame(general_card, fg_color="transparent", height=28)
        idle_row.pack(fill="x", padx=14, pady=(10, 14))
        idle_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            idle_row,
            text="Count as idle after",
            height=24,
            font=(FONT, 12),
            text_color=TEXT,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self._idle_menu = ctk.CTkOptionMenu(
            idle_row,
            values=list(_IDLE_OPTIONS),
            width=96,
            height=28,
            font=(FONT, 12),
            dropdown_font=(FONT, 12),
            fg_color=TRACK,
            button_color=TRACK,
            button_hover_color=TRACK,
            text_color=TEXT,
            dropdown_fg_color=CARD,
            dropdown_hover_color=TRACK,
            dropdown_text_color=TEXT,
            command=self._on_idle_change,
        )
        self._idle_menu.grid(row=0, column=1, sticky="e")

    def _section_card(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12, height=1)
        card.pack(fill="x", pady=(0, 10))
        return card

    # ---- rendering: Today --------------------------------------------------
    def _render_today(self) -> None:
        today = self._today_fn()
        day = self._selected_day
        self._date_label.configure(text=day_label(day, today))

        first = self._store.first_day()
        earliest = first or today
        self._prev_btn.configure(state="disabled" if day <= earliest else "normal")
        self._next_btn.configure(state="disabled" if day >= today else "normal")

        apps = merge_totals(
            self._store.totals("app", day, day), self._tracker.pending("app", day))
        sites = merge_totals(
            self._store.totals("site", day, day), self._tracker.pending("site", day))

        self._total_label.configure(text=format_duration(sum(sec for _, sec in apps)))

        names = self._browser_names()
        browser_total = sum(seconds for name, seconds in apps if name in names)
        parts: list[str] = []
        if browser_total > 0:
            parts.append(f"Browsers {format_duration(browser_total)}")
        if apps and apps[0][1] > 0:
            parts.append(f"Top {apps[0][0]}")
        self._summary_text.configure(text="  ·  ".join(parts))

        if bool(getattr(self._tracker, "paused", False)):
            self._paused_label.configure(text="  ·  Paused" if parts else "Paused")
            self._paused_label.pack(side="left")
        else:
            self._paused_label.pack_forget()

        items = apps if self._kind == "app" else sites
        self._clear(self._today_rows)
        if not items:
            ctk.CTkLabel(
                self._today_rows,
                text="Nothing tracked yet",
                font=(FONT, 12),
                text_color=MUTED,
            ).pack(pady=30)
            return

        largest = items[0][1]
        color = ACCENT if self._kind == "app" else ACCENT2
        for name, seconds in items[:50]:
            self._add_row(self._today_rows, name, seconds, largest, color, self._kind)

    # ---- rendering: History ------------------------------------------------
    def _render_history(self) -> None:
        days = self._range_days_list(self._range_days)
        daily = self._store.daily_totals("app", days[0], days[-1])
        values = [daily.get(day, 0.0) for day in days]
        self._history_days = days
        self._history_values = values

        first = self._store.first_day()
        if first is None:
            avg = 0.0
        else:
            avg_days = [day for day in days if day >= first]
            avg = (sum(daily.get(day, 0.0) for day in avg_days) / len(avg_days)
                   if avg_days else 0.0)
        self._history_avg = avg

        total = sum(values)
        self._history_summary.configure(
            text=f"Total {format_duration(total)}  ·  Daily avg {format_duration(avg)}")

        self._fill_history_rows(
            self._top_apps_list, self._store.totals("app", days[0], days[-1]), "app", ACCENT)
        self._fill_history_rows(
            self._top_sites_list, self._store.totals("site", days[0], days[-1]), "site", ACCENT2)
        self._draw_chart()

    def _range_days_list(self, count: int) -> list[str]:
        end = datetime.strptime(self._today_fn(), "%Y-%m-%d")
        start = end - timedelta(days=count - 1)
        return [(start + timedelta(days=index)).strftime("%Y-%m-%d") for index in range(count)]

    def _fill_history_rows(
        self,
        container: ctk.CTkFrame,
        rows: list[tuple[str, float]],
        kind: str,
        color: str,
    ) -> None:
        self._clear(container)
        rows = rows[:8]
        largest = max((seconds for _, seconds in rows), default=0)
        for name, seconds in rows:
            self._add_row(container, name, seconds, largest, color, kind)

    def _draw_chart(self) -> None:
        canvas = self._chart
        canvas.delete("all")
        days = self._history_days
        values = self._history_values
        if not days:
            return

        width = canvas.winfo_width()
        if width <= 1:
            width = max(self.winfo_width() - 64, 1)
        height = 180
        left = 6
        right = 6
        gap = 4
        count = len(days)
        usable = max(width - left - right, 1)
        bar_width = max((usable - gap * (count - 1)) / count, 1.0)
        top = 18
        base = height - 22
        plot_height = base - top
        maximum = max(values) if values else 0
        scale = maximum if maximum > 0 else 1
        today = self._today_fn()

        for index, (day, value) in enumerate(zip(days, values)):
            x0 = left + index * (bar_width + gap)
            x1 = x0 + bar_width
            bar_height = (value / scale) * plot_height if value > 0 else 0
            if bar_height > 0:
                canvas.create_rectangle(
                    x0, base - bar_height, x1, base,
                    fill=ACCENT2 if day == today else ACCENT,
                    outline="",
                )
            if count <= 7:
                label = datetime.strptime(day, "%Y-%m-%d").strftime("%a")[0]
            elif index % 5 == 0:
                label = str(datetime.strptime(day, "%Y-%m-%d").day)
            else:
                label = ""
            if label:
                canvas.create_text(
                    (x0 + x1) / 2, base + 5,
                    text=label,
                    anchor="n",
                    fill=MUTED,
                    font=(FONT, 9),
                )

        avg_y = base - (self._history_avg / scale) * plot_height
        canvas.create_line(
            left, avg_y, width - right, avg_y,
            fill=MUTED,
            dash=(3, 3),
        )
        canvas.create_text(
            width - right, max(avg_y - 9, 2),
            text=f"avg {format_duration(self._history_avg)}",
            anchor="e",
            fill=MUTED,
            font=(FONT, 9),
        )

    def _on_chart_click(self, event: tk.Event) -> None:
        days = self._history_days
        if not days:
            return
        width = self._chart.winfo_width()
        if width <= 1:
            return
        left = 6
        right = 6
        gap = 4
        count = len(days)
        usable = max(width - left - right, 1)
        bar_width = max((usable - gap * (count - 1)) / count, 1.0)
        if event.x < left or event.x > width - right:
            return
        index = int((event.x - left) // (bar_width + gap))
        index = max(0, min(index, count - 1))
        self.show_day(days[index])

    # ---- rendering: Settings -----------------------------------------------
    def _render_settings(self) -> None:
        for kind, container in (("app", self._app_excl_list), ("site", self._site_excl_list)):
            self._clear(container)
            values = self._store.exclusions(kind)
            if not values:
                text = "No excluded apps" if kind == "app" else "No excluded websites"
                ctk.CTkLabel(
                    container,
                    text=text,
                    font=(FONT, 11),
                    text_color=MUTED,
                    anchor="w",
                ).pack(fill="x")
                continue
            for value in values:
                self._add_exclusion_row(container, kind, value)

        if bool(getattr(self._tracker, "paused", False)):
            self._pause_switch.select()
        else:
            self._pause_switch.deselect()
        if self._get_autostart():
            self._autostart_switch.select()
        else:
            self._autostart_switch.deselect()
        self._idle_menu.set(self._idle_label())

    def _add_exclusion_row(self, container: ctk.CTkFrame, kind: str, value: str) -> None:
        row = ctk.CTkFrame(container, fg_color="transparent", height=28)
        row.pack(fill="x")
        row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            row,
            text=value,
            height=24,
            font=(FONT, 12),
            text_color=TEXT,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")

        ctk.CTkButton(
            row,
            text="✕",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=TRACK,
            text_color=MUTED,
            font=(FONT, 12),
            command=lambda k=kind, v=value: self._remove_exclusion(k, v),
        ).grid(row=0, column=1)

    def _idle_label(self) -> str:
        raw = self._store.get_setting("idle_seconds", "30")
        try:
            seconds = int(raw) if raw is not None else 30
        except (TypeError, ValueError):
            seconds = 30
        return min(_IDLE_CHOICES, key=lambda label: abs(_IDLE_CHOICES[label] - seconds))

    # ---- rows and menus ----------------------------------------------------
    @staticmethod
    def _short_name(name: str) -> str:
        return name if len(name) <= 32 else name[:31] + "…"

    @staticmethod
    def _clear(widget: tk.Misc) -> None:
        for child in widget.winfo_children():
            child.destroy()

    def _add_row(
        self,
        parent: tk.Misc,
        name: str,
        seconds: float,
        largest: float,
        color: str,
        kind: str,
    ) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent", height=40)
        row.pack(fill="x", pady=(0, 4))
        row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            row,
            text=self._short_name(name),
            height=22,
            font=(FONT, 12),
            text_color=TEXT,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkLabel(
            row,
            text=format_duration(seconds),
            height=22,
            font=(FONT, 12),
            text_color=MUTED,
            anchor="e",
        ).grid(row=0, column=1, sticky="e")

        bar = ctk.CTkProgressBar(
            row,
            height=4,
            corner_radius=2,
            fg_color=TRACK,
            progress_color=color,
        )
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        bar.set(min(1.0, seconds / largest) if largest > 0 else 0)

        menu = tk.Menu(
            row,
            tearoff=0,
            bg=CARD,
            fg=TEXT,
            activebackground=TRACK,
            activeforeground=TEXT,
        )
        menu.add_command(
            label=f"Exclude {name}",
            command=lambda n=name, k=kind: self._exclude(k, n),
        )
        self._bind_row_menu(row, menu)

    def _bind_row_menu(self, widget: tk.Misc, menu: tk.Menu) -> None:
        widget.bind("<Button-3>", lambda event, m=menu: self._popup_menu(m, event))
        for child in widget.winfo_children():
            self._bind_row_menu(child, menu)

    def _popup_menu(self, menu: tk.Menu, event: tk.Event) -> None:
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # ---- actions -----------------------------------------------------------
    def _prev_day(self) -> None:
        day = datetime.strptime(self._selected_day, "%Y-%m-%d") - timedelta(days=1)
        self._selected_day = day.strftime("%Y-%m-%d")
        self.refresh()

    def _next_day(self) -> None:
        day = datetime.strptime(self._selected_day, "%Y-%m-%d") + timedelta(days=1)
        if day.strftime("%Y-%m-%d") > self._today_fn():
            return
        self._selected_day = day.strftime("%Y-%m-%d")
        self.refresh()

    def _on_kind_change(self, value: str) -> None:
        self._kind = "app" if value == "Apps" else "site"
        self.refresh()

    def _on_range_change(self, value: str) -> None:
        self._range_days = 7 if value == "7 days" else 30
        self.refresh()

    def _exclude(self, kind: str, name: str) -> None:
        self._store.add_exclusion(kind, name)
        self._tracker.reload_settings()
        self.refresh()

    def _remove_exclusion(self, kind: str, value: str) -> None:
        self._store.remove_exclusion(kind, value)
        self._tracker.reload_settings()
        self.refresh()

    def _add_app(self) -> None:
        value = self._app_entry.get().strip()
        if not value:
            return
        self._store.add_exclusion("app", value)
        self._tracker.reload_settings()
        self._app_entry.delete(0, "end")
        self.refresh()

    def _add_site(self) -> None:
        raw = self._site_entry.get().strip()
        if not raw:
            return
        value = domain_from_url(raw) or raw.strip().lower()
        self._store.add_exclusion("site", value)
        self._tracker.reload_settings()
        self._site_entry.delete(0, "end")
        self.refresh()

    def _toggle_autostart(self) -> None:
        self._set_autostart(bool(self._autostart_switch.get()))
        self._tracker.reload_settings()
        self.refresh()

    def _toggle_pause(self) -> None:
        self._tracker.paused = bool(self._pause_switch.get())
        self._tracker.reload_settings()
        self.refresh()

    def _on_idle_change(self, value: str) -> None:
        seconds = _IDLE_CHOICES.get(value)
        if seconds is None:
            return
        self._store.set_setting("idle_seconds", str(seconds))
        self._tracker.reload_settings()
        self.refresh()
