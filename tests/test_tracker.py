import time

import pytest

from screentime import tracker as tracker_module
from screentime.tracker import Tracker
from screentime.winapi import Foreground

TODAY = "2026-11-20"


class FakeStore:
    def __init__(self):
        self.settings = {}
        self.exclusion_values = {"app": [], "site": []}
        self.added = []
        self.app_paths = {}

    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value

    def set_app_path(self, name, path):
        self.app_paths[name] = path

    def exclusions(self, kind):
        return list(self.exclusion_values[kind])

    def add_usage(self, rows):
        self.added.append(list(rows))


class FakeClock:
    def __init__(self, value=0.0):
        self.value = value

    def __call__(self):
        return self.value


def code_foreground():
    return Foreground(hwnd=1, exe="code.exe", path="", title="t")


def chrome_foreground():
    return Foreground(hwnd=2, exe="chrome.exe", path="", title="t")


def make_tracker(
    store=None,
    get_foreground=None,
    get_idle=None,
    get_url=None,
    clock=None,
):
    if store is None:
        store = FakeStore()
    if get_foreground is None:
        get_foreground = code_foreground
    if get_idle is None:
        get_idle = lambda: 0.0
    if get_url is None:
        get_url = lambda hwnd, exe: None
    if clock is None:
        clock = FakeClock()
    names = {"chrome.exe": "Google Chrome", "code.exe": "Code"}
    return Tracker(
        store,
        get_foreground=get_foreground,
        get_idle=get_idle,
        get_url=get_url,
        app_name=lambda exe, path: names[exe],
        clock=clock,
        today=lambda: TODAY,
    )


def test_first_tick_counts_nothing():
    tracker = make_tracker()
    tracker.tick()
    assert tracker.pending("app", TODAY) == {}


def test_counts_app_seconds():
    calls = []

    def get_url(hwnd, exe):
        calls.append((hwnd, exe))
        return "https://example.com/"

    clock = FakeClock()
    tracker = make_tracker(get_url=get_url, clock=clock)
    for t in (0, 1, 2, 3):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {"Code": 3.0}
    assert tracker.current_app == "Code"
    assert tracker.current_site is None
    assert calls == []


def test_gap_over_max_not_counted():
    clock = FakeClock()
    tracker = make_tracker(clock=clock)
    tracker.tick()
    clock.value = 10
    tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    clock.value = 11
    tracker.tick()
    assert tracker.pending("app", TODAY) == {"Code": 1.0}


def test_idle_not_counted():
    store = FakeStore()
    clock = FakeClock()
    idle = [0.0]
    tracker = make_tracker(store=store, get_idle=lambda: idle[0], clock=clock)
    tracker.tick()
    idle[0] = 400
    clock.value = 1
    tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    assert tracker.current_app is None
    store.settings["idle_seconds"] = "600"
    tracker.reload_settings()
    clock.value = 2
    tracker.tick()
    assert tracker.pending("app", TODAY) == {"Code": 1.0}


def test_paused_not_counted():
    clock = FakeClock()
    tracker = make_tracker(clock=clock)
    tracker.paused = True
    for t in (0, 1, 2):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    assert tracker.current_app is None


def test_foreground_none_not_counted():
    clock = FakeClock()
    tracker = make_tracker(get_foreground=lambda: None, clock=clock)
    for t in (0, 1, 2):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    assert tracker.current_app is None


@pytest.mark.parametrize("excluded", ["code", "code.exe"])
def test_app_exclusion_by_name_and_exe(excluded):
    store = FakeStore()
    store.exclusion_values["app"] = [excluded]
    clock = FakeClock()
    tracker = make_tracker(store=store, clock=clock)
    for t in (0, 1, 2):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    assert tracker.pending("site", TODAY) == {}
    assert tracker.current_app is None


def test_browser_counts_app_and_site():
    clock = FakeClock()
    tracker = make_tracker(
        get_foreground=chrome_foreground,
        get_url=lambda hwnd, exe: "https://www.youtube.com/x",
        clock=clock,
    )
    for t in (0, 1, 2, 3):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {"Google Chrome": 3.0}
    assert tracker.pending("site", TODAY) == {"youtube.com": 3.0}
    assert tracker.current_site == "youtube.com"


@pytest.mark.parametrize("url", ["chrome://newtab", None])
def test_browser_internal_page_counts_app_only(url):
    clock = FakeClock()
    tracker = make_tracker(
        get_foreground=chrome_foreground,
        get_url=lambda hwnd, exe: url,
        clock=clock,
    )
    for t in (0, 1, 2):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {"Google Chrome": 2.0}
    assert tracker.pending("site", TODAY) == {}
    assert tracker.current_site is None


@pytest.mark.parametrize(
    "url,blocked",
    [
        ("https://youtube.com/x", True),
        ("https://m.youtube.com/x", True),
        ("https://notyoutube.com/x", False),
    ],
)
def test_site_exclusion_subdomains(url, blocked):
    store = FakeStore()
    store.exclusion_values["site"] = ["youtube.com"]
    clock = FakeClock()
    tracker = make_tracker(
        store=store,
        get_foreground=chrome_foreground,
        get_url=lambda hwnd, exe: url,
        clock=clock,
    )
    for t in (0, 1):
        clock.value = t
        tracker.tick()
    if blocked:
        assert tracker.pending("app", TODAY) == {}
        assert tracker.pending("site", TODAY) == {}
        assert tracker.current_app is None
        assert tracker.current_site is None
    else:
        assert tracker.pending("app", TODAY) == {"Google Chrome": 1.0}
        assert tracker.pending("site", TODAY) == {"notyoutube.com": 1.0}


def test_browser_names_saved():
    store = FakeStore()
    clock = FakeClock()
    tracker = make_tracker(
        store=store,
        get_foreground=chrome_foreground,
        get_url=lambda hwnd, exe: "https://example.com/",
        clock=clock,
    )
    for t in (0, 1):
        clock.value = t
        tracker.tick()
    assert tracker.browser_names == {"Google Chrome"}
    assert store.settings["browser_names"] == "Google Chrome"
    loaded = make_tracker(store=store)
    assert loaded.browser_names == {"Google Chrome"}


def test_flush_writes_and_clears():
    store = FakeStore()
    clock = FakeClock()
    tracker = make_tracker(store=store, clock=clock)
    for t in (0, 1, 2, 3):
        clock.value = t
        tracker.tick()
    tracker.flush()
    assert len(store.added) == 1
    assert ("2026-11-20", "app", "Code", 3.0) in store.added[0]
    assert tracker.pending("app", TODAY) == {}
    tracker.flush()
    assert len(store.added) == 1


def test_auto_flush_after_30s():
    store = FakeStore()
    clock = FakeClock()
    tracker = make_tracker(store=store, clock=clock)
    for t in range(31):
        clock.value = t
        tracker.tick()
    assert store.added


def test_exception_in_callable_counts_nothing():
    clock = FakeClock()

    def boom():
        raise RuntimeError("boom")

    tracker = make_tracker(get_foreground=boom, clock=clock)
    for t in (0, 1):
        clock.value = t
        tracker.tick()
    assert tracker.pending("app", TODAY) == {}
    assert tracker.current_app is None


def test_thread_start_stop(monkeypatch):
    monkeypatch.setattr(tracker_module, "POLL_SECONDS", 0.01)
    store = FakeStore()
    tracker = make_tracker(store=store, clock=time.monotonic)
    tracker.start()
    time.sleep(0.3)
    started = time.monotonic()
    tracker.stop()
    assert time.monotonic() - started < 3.0
    assert tracker.pending("app", TODAY) == {}
    rows = [row for call in store.added for row in call]
    assert any(
        row[0] == TODAY and row[1] == "app" and row[2] == "Code" and row[3] > 0
        for row in rows
    )


def test_app_path_saved_once_and_not_for_scripts():
    store = FakeStore()
    clock = FakeClock(0.0)
    fg = [Foreground(hwnd=1, exe="code.exe", path="C:/x/Code.exe", title="t")]
    t = Tracker(store, lambda: fg[0], lambda: 0.0, lambda h, e: None,
                lambda exe, path: path[7:] if path.startswith("script:") else "Code",
                clock=clock, today=lambda: "2026-11-20")
    for i in range(3):
        clock.value = float(i); t.tick()
    assert store.app_paths == {"Code": "C:/x/Code.exe"}
    fg[0] = Foreground(hwnd=2, exe="python.exe", path="script:Tool", title="t")
    clock.value = 3.0; t.tick()
    assert "Tool" not in store.app_paths


def test_settings_reloaded_periodically_including_pause():
    store = FakeStore()
    clock = FakeClock(0.0)
    t = Tracker(store, lambda: Foreground(hwnd=1, exe="code.exe", path="", title="t"),
                lambda: 0.0, lambda h, e: None, lambda exe, path: "Code",
                clock=clock, today=lambda: "2026-11-20")
    clock.value = 0.0; t.tick()
    store.settings["paused"] = "1"            # written by the window process
    for i in range(1, 12):
        clock.value = float(i); t.tick()
    assert t.paused is True
    before = t.pending("app", "2026-11-20").get("Code", 0.0) + sum(
        r[3] for call in store.added for r in call if r[2] == "Code")
    for i in range(12, 15):
        clock.value = float(i); t.tick()
    after = t.pending("app", "2026-11-20").get("Code", 0.0) + sum(
        r[3] for call in store.added for r in call if r[2] == "Code")
    assert after == before
