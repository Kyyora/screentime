from __future__ import annotations

import threading

import pytest

from screentime.db import Store


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


def test_add_usage_accumulates(store):
    store.add_usage([("2026-11-20", "app", "Chrome", 10)])
    store.add_usage([("2026-11-20", "app", "Chrome", 10)])

    assert store.totals("app", "2026-11-20", "2026-11-20") == [("Chrome", 20.0)]


def test_add_usage_ignores_non_positive(store):
    store.add_usage([
        ("2026-11-20", "app", "Chrome", 0),
        ("2026-11-20", "app", "Firefox", -5),
    ])

    assert store.totals("app", "2026-11-20", "2026-11-20") == []


def test_add_usage_bad_kind_writes_nothing(store):
    with pytest.raises(ValueError):
        store.add_usage([
            ("2026-11-20", "app", "Chrome", 10),
            ("2026-11-20", "bogus", "x", 5),
        ])

    assert store.totals("app", "2026-11-20", "2026-11-20") == []


def test_totals_range_and_order(store):
    store.add_usage([
        ("2026-11-18", "app", "Alpha", 100),
        ("2026-11-19", "app", "Alpha", 30),
        ("2026-11-19", "app", "Beta", 50),
        ("2026-11-20", "app", "Beta", 20),
        ("2026-11-20", "app", "Gamma", 70),
    ])

    assert store.totals("app", "2026-11-19", "2026-11-20") == [
        ("Beta", 70.0),
        ("Gamma", 70.0),
        ("Alpha", 30.0),
    ]
    assert store.totals("app", "2026-11-18", "2026-11-18") == [("Alpha", 100.0)]


def test_totals_kinds_separate(store):
    store.add_usage([
        ("2026-11-20", "app", "Chrome", 10),
        ("2026-11-20", "site", "Chrome", 20),
    ])

    assert store.totals("app", "2026-11-20", "2026-11-20") == [("Chrome", 10.0)]
    assert store.totals("site", "2026-11-20", "2026-11-20") == [("Chrome", 20.0)]


def test_daily_totals(store):
    store.add_usage([
        ("2026-11-18", "app", "Alpha", 100),
        ("2026-11-19", "app", "Alpha", 10),
        ("2026-11-19", "app", "Beta", 5),
        ("2026-11-20", "app", "Alpha", 2),
        ("2026-11-21", "app", "Gamma", 7),
    ])

    assert store.daily_totals("app", "2026-11-19", "2026-11-20") == {
        "2026-11-19": 15.0,
        "2026-11-20": 2.0,
    }
    assert store.daily_totals("app", "2026-11-17", "2026-11-20") == {
        "2026-11-18": 100.0,
        "2026-11-19": 15.0,
        "2026-11-20": 2.0,
    }


def test_first_day(store):
    assert store.first_day() is None

    store.add_usage([
        ("2026-11-20", "app", "Chrome", 1),
        ("2026-11-18", "app", "Chrome", 1),
        ("2026-11-22", "app", "Chrome", 1),
    ])

    assert store.first_day() == "2026-11-18"


def test_exclusions_normalised(store):
    store.add_exclusion("app", "  Spotify ")
    store.add_exclusion("app", "spotify")
    store.add_exclusion("app", "")

    assert store.exclusions("app") == ["spotify"]
    assert store.exclusions("site") == []


def test_remove_exclusion(store):
    store.add_exclusion("app", "Spotify")
    store.remove_exclusion("app", "SPOTIFY")

    assert store.exclusions("app") == []

    store.remove_exclusion("app", "missing")


def test_settings(store):
    assert store.get_setting("x") is None
    assert store.get_setting("x", "d") == "d"

    store.set_setting("x", "one")
    store.set_setting("x", "two")

    assert store.get_setting("x") == "two"


def test_threads(store):
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(200):
                store.add_usage([("2026-11-20", "app", "A", 1)])
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert store.totals("app", "2026-11-20", "2026-11-20") == [("A", 1600.0)]


def test_file_persists(tmp_path):
    path = str(tmp_path / "screentime.db")

    store = Store(path)
    store.add_usage([("2026-11-20", "app", "Chrome", 12.5)])
    store.close()
    store.close()

    reopened = Store(path)
    try:
        assert reopened.totals("app", "2026-11-20", "2026-11-20") == [
            ("Chrome", 12.5)
        ]
    finally:
        reopened.close()


def test_app_path(store):
    assert store.app_path("Code") is None
    store.set_app_path("Code", "C:/a.exe")
    store.set_app_path("Code", "C:/b.exe")
    assert store.app_path("Code") == "C:/b.exe"
