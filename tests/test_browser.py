import pytest

from screentime.browser import domain_from_url, is_browser


@pytest.mark.parametrize("text,expected", [
    ("https://www.youtube.com/watch?v=1", "youtube.com"),
    ("youtube.com/@x/videos", "youtube.com"),
    ("http://localhost:8080/a", "localhost"),
    ("https://Docs.GitHub.com/en", "docs.github.com"),
    ("chrome://settings", None),
    ("edge://newtab", None),
    ("about:blank", None),
    ("file:///C:/x.html", None),
    ("how to cook rice", None),
    ("", None),
    ("searchword", None),
])
def test_domain_from_url(text, expected):
    assert domain_from_url(text) == expected


def test_is_browser():
    assert is_browser("Chrome.exe") and is_browser("firefox.exe") and not is_browser("code.exe")
