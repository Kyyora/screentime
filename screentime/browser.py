"""Read the current URL / domain from a browser window via Windows UI Automation."""
from __future__ import annotations

from urllib.parse import urlsplit

BROWSERS = {
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox",
    "brave.exe": "Brave",
    "opera.exe": "Opera",
    "vivaldi.exe": "Vivaldi",
}


def is_browser(exe: str) -> bool:
    return exe.lower() in BROWSERS


def domain_from_url(text: str) -> str | None:
    """'https://www.youtube.com/watch?v=1' -> 'youtube.com'. Bare 'github.com/x' works too.
    Returns None for empty text, search terms, and internal pages (chrome://, about:, edge://)."""
    t = (text or "").strip()
    if not t or " " in t:
        return None
    low = t.lower()
    if "://" in low:
        scheme = low.split("://", 1)[0]
        if scheme not in ("http", "https"):
            return None
    elif low.startswith(("about:", "file:", "data:", "javascript:")):
        return None
    else:
        t = "http://" + t
    host = (urlsplit(t).hostname or "").lower().rstrip(".")
    if "." not in host and host != "localhost":
        return None
    if host.startswith("www."):
        host = host[4:]
    return host or None


_cache: dict[int, object] = {}


def _value(ctrl) -> str:
    """Address-bar text. Edit controls expose ValuePattern; Firefox's combobox only LegacyIAccessible."""
    try:
        return ctrl.GetPattern(10002).Value  # UIA_ValuePatternId
    except Exception:
        return ctrl.GetLegacyIAccessiblePattern().Value


def get_browser_url(hwnd: int, exe: str) -> str | None:
    """Return the address-bar text of the browser window, or None. Never raises."""
    try:
        import uiautomation as auto

        ctrl = _cache.get(hwnd)
        if ctrl is not None:
            try:
                return _value(ctrl)
            except Exception:
                _cache.pop(hwnd, None)
        win = auto.ControlFromHandle(hwnd)
        if win is None:
            return None
        if exe.lower() == "firefox.exe":
            ctrl = win.Control(AutomationId="urlbar-input", searchDepth=8)
        else:
            ctrl = win.EditControl(searchDepth=12)
        if not ctrl.Exists(0, 0):
            return None
        val = _value(ctrl)
        if len(_cache) > 50:
            _cache.clear()
        _cache[hwnd] = ctrl
        return val
    except Exception:
        return None
