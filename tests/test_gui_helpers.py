import pytest

from screentime.gui import day_label, format_duration, merge_totals


@pytest.mark.parametrize("seconds,expected", [
    (0, "0m"),
    (59, "0m"),
    (61, "1m"),
    (3600, "1h 0m"),
    (3725, "1h 2m"),
    (90061, "25h 1m"),
    (-5, "0m"),
])
def test_format_duration(seconds, expected):
    assert format_duration(seconds) == expected


def test_day_label():
    assert day_label("2026-11-21", "2026-11-21") == "Today"
    assert day_label("2026-11-20", "2026-11-21") == "Yesterday"
    assert day_label("2026-11-16", "2026-11-21") == "Mon, Nov 16"
    assert day_label("2026-11-06", "2026-11-21") == "Fri, Nov 6"


def test_merge_totals():
    assert merge_totals([("A", 10), ("B", 5)], {"B": 10, "C": 1}) == [
        ("B", 15), ("A", 10), ("C", 1)]


def test_merge_totals_tie_by_name():
    assert merge_totals([("Beta", 5), ("Alpha", 5)], {"Gamma": 5}) == [
        ("Alpha", 5), ("Beta", 5), ("Gamma", 5)]
