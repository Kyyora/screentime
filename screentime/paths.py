"""Where things live, for the three ways Screentime runs:

- from source (python -m screentime / Screentime.pyw): data in %LOCALAPPDATA%\\Screentime
- installed (Screentime.exe, installer):              data in %LOCALAPPDATA%\\Screentime
- portable  (Screentime.exe + portable.txt next to it): data in <app folder>\\data
"""
from __future__ import annotations

import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else SOURCE_ROOT
RESOURCE_DIR = getattr(sys, "_MEIPASS", SOURCE_ROOT) if FROZEN else SOURCE_ROOT
WEB_DIR = os.path.join(RESOURCE_DIR, "web")
PORTABLE = FROZEN and os.path.exists(os.path.join(APP_DIR, "portable.txt"))

if PORTABLE:
    DATA_DIR = os.path.join(APP_DIR, "data")
else:
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Screentime")


def mode() -> str:
    """'portable', 'installed' or 'source'."""
    if not FROZEN:
        return "source"
    return "portable" if PORTABLE else "installed"


def instance_tag() -> str:
    """Short id of the data folder, so a portable copy and an installed copy don't block each other."""
    import hashlib
    return hashlib.sha1(os.path.normcase(os.path.abspath(DATA_DIR)).encode()).hexdigest()[:8]


def _pythonw() -> str:
    w = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return w if os.path.exists(w) else sys.executable


def launch_args(*args: str) -> list[str]:
    """Command line that starts Screentime with the given arguments (e.g. '--window')."""
    if FROZEN:
        return [sys.executable, *args]
    return [_pythonw(), os.path.join(SOURCE_ROOT, "Screentime.pyw"), *args]
