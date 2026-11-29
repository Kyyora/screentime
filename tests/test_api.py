from screentime.api import Api, day_label
from screentime.db import Store


class FakeTracker:
    def __init__(self):
        self.paused = False
        self.current_app = None
        self.current_site = None
        self.browser_names = {"Google Chrome"}
        self.extra = {"app": {"Code": 60.0}, "site": {}}
        self.reloads = 0

    def pending(self, kind, day):
        return dict(self.extra[kind]) if day == "2026-11-21" else {}

    def reload_settings(self):
        self.reloads += 1


def make():
    s = Store(":memory:")
    s.add_usage([
        ("2026-11-21", "app", "Code", 600), ("2026-11-21", "app", "Google Chrome", 300),
        ("2026-11-21", "site", "youtube.com", 200), ("2026-11-19", "app", "Code", 1200),
    ])
    t = FakeTracker()
    flag = {"on": False}
    api = Api(s, t, ":memory:", today=lambda: "2026-11-21", icon_for=lambda p: "data:x" if p else "",
              get_autostart=lambda: flag["on"], set_autostart=lambda v: flag.update(on=v))
    return api, s, t


def test_day_merges_pending_and_browsers():
    api, _, _ = make()
    d = api.day()
    assert d["label"] == "Today" and d["total"] == 960.0 and d["browsers"] == 300.0
    assert d["apps"][0] == {"name": "Code", "seconds": 660.0}
    assert d["sites"] == [{"name": "youtube.com", "seconds": 200.0}]
    assert d["has_prev"] is True and d["has_next"] is False


def test_past_day_has_no_pending():
    api, _, _ = make()
    d = api.day("2026-11-19")
    assert d["total"] == 1200.0 and d["has_next"] is True and d["has_prev"] is False


def test_week_shape_and_average():
    api, _, _ = make()
    w = api.week(7)
    assert [x["day"] for x in w["days"]][0] == "2026-11-15" and w["days"][-1]["day"] == "2026-11-21"
    assert w["days"][-1]["seconds"] == 960.0 and w["days"][-3]["seconds"] == 1200.0
    assert w["total"] == 2160.0
    assert w["average"] == 2160.0 / 3       # first_day is 11-19 -> 3 counted days
    assert w["max"] == 1200.0 and w["days"][0]["letter"] == "S"
    assert w["has_next"] is False and w["has_prev"] is False and w["end"] == "2026-11-21"
    assert api.week(7, "2026-11-14")["has_next"] is True


def test_icon_uses_stored_path():
    api, s, _ = make()
    assert api.icon("Code") == ""
    s.set_app_path("Code", "C:/code.exe")
    assert api.icon("Code") == "data:x"


def test_settings_roundtrip():
    api, _, t = make()
    st = api.exclude("site", "https://www.YouTube.com/watch")
    assert st["excluded_sites"] == ["youtube.com"] and t.reloads == 1
    st = api.exclude("app", " Spotify ")
    assert st["excluded_apps"] == ["spotify"]
    assert api.unexclude("app", "spotify")["excluded_apps"] == []
    assert api.set_idle(120)["idle_seconds"] == 120
    assert api.set_paused(True)["paused"] is True and t.paused is True
    assert api.set_autostart(True)["autostart"] is True
    assert api.settings()["idle_choices"][0] == ["30 sec", 30]


def test_day_label():
    assert day_label("2026-11-06", "2026-11-21") == "Fri, Nov 6"


class FakeUpdates:
    def __init__(self):
        self.applied = None

    def check(self):
        return {"latest": "9.0.0", "available": True, "can_apply": True, "error": None}

    def apply(self, info):
        self.applied = info
        return ""


def test_update_check_and_apply():
    s = Store(":memory:")
    quits = []
    fake = FakeUpdates()
    api = Api(s, FakeTracker(), ":memory:", today=lambda: "2026-11-21", icon_for=lambda p: "",
              get_autostart=lambda: False, set_autostart=lambda v: None,
              updates=fake, on_quit=lambda: quits.append(1))
    a = api.about()
    assert a["latest"] is None and not a["available"] and a["auto_check"]
    a = api.check_update()
    assert a["latest"] == "9.0.0" and a["available"] and a["can_apply"]
    assert api.set_auto_update(False)["auto_check"] is False
    assert api.apply_update() == {"error": None}
    assert fake.applied["latest"] == "9.0.0" and quits == [1]
