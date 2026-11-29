from screentime import updater
from screentime.updater import is_newer, parse_version, pick_asset


def test_parse_version():
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("1.10") == (1, 10)
    assert parse_version("v2.0.0-beta") == (2, 0, 0)
    assert parse_version("") == (0,)


def test_is_newer():
    assert is_newer("1.0.1", "1.0.0")
    assert is_newer("v1.10.0", "1.9.9")
    assert not is_newer("1.0", "1.0.0")
    assert not is_newer("0.9.9", "1.0.0")


REL = {"assets": [
    {"name": "Screentime-Portable-1.1.0.zip", "browser_download_url": "z"},
    {"name": "Screentime-Setup-1.1.0.exe", "browser_download_url": "s"},
]}


def test_pick_asset():
    assert pick_asset(REL, "Setup")["browser_download_url"] == "s"
    assert pick_asset(REL, "Portable")["browser_download_url"] == "z"
    assert pick_asset({"assets": []}, "Setup") is None


def test_apply_from_source_refuses():
    assert "git pull" in updater.apply({"available": True})
