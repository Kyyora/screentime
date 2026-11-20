"""Thin Win32 helpers: foreground window, idle time, friendly app names, autostart."""
from __future__ import annotations

import ctypes
import os
import sys
import winreg
from ctypes import wintypes
from dataclasses import dataclass

import psutil

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32


@dataclass(frozen=True)
class Foreground:
    hwnd: int
    exe: str    # lower-case file name, e.g. "chrome.exe"
    path: str   # full exe path ("" if unknown). For script runtimes (python, java, node)
                # this is "script:<Name>" instead, see script_name() and D7.
    title: str


RUNTIMES = {"python.exe", "pythonw.exe", "py.exe", "pyw.exe", "java.exe", "javaw.exe", "node.exe"}
_GENERIC_STEMS = {"__main__", "main", "run", "app", "start", "index", "launcher", "cli", "tray",
                  "worker", "gui", "ui", "server", "backend", "service", "daemon", "script", "src"}
_PY_OPTS_WITH_ARG = {"-X", "-W", "-Q"}


def _nice(stem: str) -> str:
    stem = stem.strip()
    return stem if any(c.isupper() for c in stem) else stem[:1].upper() + stem[1:]


def _stem_or_parent(arg: str) -> str:
    """'C:/x/polarchivous.py' -> 'polarchivous'; 'C:/x/Polarchivous/main.py' -> 'Polarchivous'."""
    p = arg.replace("\\", "/").rstrip("/")
    parts = p.split("/")
    stem = os.path.splitext(parts[-1])[0]
    if stem.lower() in _GENERIC_STEMS and len(parts) > 1 and parts[-2]:
        return parts[-2]
    return stem


def script_name(exe: str, cmdline: list[str], cwd: str = "") -> str | None:
    """Name of the program a runtime is running, from its command line, or None.
    python [opts] script.py | python -m pkg.mod | java -jar app.jar | java [opts] com.x.Main | node app.js
    A generic module name ('-m app') falls back to the working folder's name (cwd)."""
    args = cmdline[1:]
    i = 0
    if exe.startswith(("python", "py")):
        while i < len(args):
            a = args[i]
            if a == "-m" and i + 1 < len(args):
                mod = args[i + 1].split(".")
                mod = [m for m in mod if m.lower() not in _GENERIC_STEMS]
                if mod:
                    return _nice(mod[0])
                base = os.path.basename(cwd.replace("\\", "/").rstrip("/")) if cwd else ""
                return _nice(base or args[i + 1])
            if a == "-c":
                return None
            if a in _PY_OPTS_WITH_ARG:
                i += 2
                continue
            if a.startswith("-"):
                i += 1
                continue
            return _nice(_stem_or_parent(a))
        return None
    if exe.startswith("java"):
        while i < len(args):
            a = args[i]
            if a == "-jar" and i + 1 < len(args):
                return _nice(_stem_or_parent(args[i + 1]))
            if a in ("-cp", "-classpath", "--class-path", "-p", "--module-path"):
                i += 2
                continue
            if a.startswith("-"):
                i += 1
                continue
            return _nice(a.split(".")[-1])
        return None
    if exe == "node.exe":
        for a in args:
            if not a.startswith("-"):
                return _nice(_stem_or_parent(a))
    return None


def get_foreground() -> Foreground | None:
    """The active window and its process, or None (no window, desktop, access denied)."""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    try:
        proc = psutil.Process(pid.value)
        exe = proc.name().lower()
        try:
            path = proc.exe()
        except Exception:
            path = ""
        if exe in RUNTIMES:
            try:
                try:
                    cwd = proc.cwd()
                except Exception:
                    cwd = ""
                name = script_name(exe, proc.cmdline(), cwd)
            except Exception:
                name = None
            if name:
                path = "script:" + name
    except Exception:
        return None
    n = _user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    _user32.GetWindowTextW(hwnd, buf, n + 1)
    return Foreground(int(hwnd), exe, path, buf.value)


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input (system-wide)."""
    lii = _LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(lii)
    if not _user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    ticks = _kernel32.GetTickCount() & 0xFFFFFFFF
    return ((ticks - lii.dwTime) & 0xFFFFFFFF) / 1000.0


_audio_cache: tuple[float, set[str]] = (0.0, set())


def exes_playing_audio() -> set[str]:
    """Lower-case exe names that are producing sound right now (peak level > 0).
    Cached for 2 s. Never raises (returns an empty set on error)."""
    global _audio_cache
    import time

    now = time.monotonic()
    if now - _audio_cache[0] < 2.0:
        return _audio_cache[1]
    playing: set[str] = set()
    try:
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation

        for s in AudioUtilities.GetAllSessions():
            if s.Process is None or s.State != 1:
                continue
            try:
                meter = s._ctl.QueryInterface(IAudioMeterInformation)
                if meter.GetPeakValue() > 0.0005:
                    playing.add(s.Process.name().lower())
            except Exception:
                continue
    except Exception:
        playing = set()
    _audio_cache = (now, playing)
    return playing


def effective_idle_seconds() -> float:
    """Idle seconds, but 0 while the foreground app is playing audio (D8: media keeps counting).
    The audio check only runs once input has been idle for 20 s, so it costs nothing normally."""
    idle = get_idle_seconds()
    if idle < 20:
        return idle
    fg = get_foreground()
    if fg is not None and fg.exe in exes_playing_audio():
        return 0.0
    return idle


_names: dict[str, str] = {}


def friendly_name(exe: str, path: str) -> str:
    """'Visual Studio Code' for Code.exe; falls back to the exe stem ('notepad'). Cached.
    A 'script:<Name>' path (runtimes, see get_foreground) returns <Name>."""
    if path.startswith("script:"):
        return path[7:]
    if exe in _names:
        return _names[exe]
    name = ""
    if path:
        try:
            import win32api

            langs = win32api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")
            if langs:
                lang, cp = langs[0]
                key = rf"\StringFileInfo\{lang:04x}{cp:04x}\FileDescription"
                name = (win32api.GetFileVersionInfo(path, key) or "").strip()
        except Exception:
            name = ""
    if not name or len(name) > 40:
        name = os.path.splitext(exe)[0]
        name = name[:1].upper() + name[1:]
    _names[exe] = name
    return name


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_NAME = "Screentime"


def _launch_command() -> str:
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f'"{pyw}" "{os.path.join(root, "run.pyw")}" --minimized'


def get_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            winreg.QueryValueEx(k, _RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, _RUN_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, _RUN_NAME)
            except OSError:
                pass
