"""Thin Win32 helpers: foreground window, idle time, friendly app names, autostart."""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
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
_GENERIC_STEMS = {"__main__", "main", "app", "start", "index", "launcher", "cli", "tray",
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
        if exe == "applicationframehost.exe":       # Store/UWP apps: the real app is a child window
            real = _uwp_child_pid(hwnd, pid.value)
            if not real:
                return None
            proc = psutil.Process(real)
            exe = proc.name().lower()
        if exe in SHELL_OVERLAYS:
            return None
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


# Start menu, search, lock screen, task switcher, notification panels: not "using an app".
SHELL_OVERLAYS = {"startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchapp.exe",
                  "searchhost.exe", "searchui.exe", "lockapp.exe", "textinputhost.exe"}

_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _uwp_child_pid(hwnd: int, host_pid: int) -> int:
    """PID of the first child window of an ApplicationFrameHost frame owned by another process."""
    found = [0]

    def cb(child, _):
        p = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(child, ctypes.byref(p))
        if p.value and p.value != host_pid:
            found[0] = p.value
            return False
        return True

    _user32.EnumChildWindows(hwnd, _EnumProc(cb), 0)
    return found[0]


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

# Descriptions that name a runtime/framework rather than the app -> use the exe name instead.
_GENERIC_DESCRIPTIONS = {"bun", "electron", "python", "node.js javascript runtime", "node.js",
                         "java(tm) platform se binary", "openjdk platform binary", "nw.js", "cef"}
_WINDOWS_PRODUCT = "microsoft windows operating system"


def _version_strings(path: str) -> tuple[str, str]:
    """(FileDescription, ProductName) from the exe's version resource; ("", "") if none."""
    try:
        import win32api

        lang, cp = win32api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")[0]
        out = []
        for key in ("FileDescription", "ProductName"):
            try:
                v = win32api.GetFileVersionInfo(path, rf"\StringFileInfo\{lang:04x}{cp:04x}\{key}")
            except Exception:
                v = ""
            out.append((v or "").strip())
        return out[0], out[1]
    except Exception:
        return "", ""


def clean_name(description: str, product: str, exe: str) -> str:
    """Pick a short, human app name (D7 + owner feedback 2026-11-21):
    'T3 Code (Nightly)' -> 'T3 Code'; 'qBittorrent - A Bittorrent Client' -> 'qBittorrent';
    'MPC-HC (x64)' -> 'MPC-HC'; 'PowerToys.Runner' + product 'PowerToys' -> 'PowerToys';
    'Bun' (opencode.exe) -> 'Opencode'; '' -> product, else the exe stem."""
    def tidy(v: str) -> str:
        v = v.replace("®", "").replace("™", "").replace("(R)", "").replace("(TM)", "")
        v = re.split(r"\s+[-–—|:]\s+", v, maxsplit=1)[0]
        while True:
            t = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]\s*$", "", v).strip()
            if t == v:
                break
            v = t
        return " ".join(v.split())

    stem = os.path.splitext(exe)[0]
    stem_name = stem[:1].upper() + stem[1:]
    desc, prod = tidy(description), tidy(product)
    if prod.lower().replace(" ", "") == _WINDOWS_PRODUCT.replace(" ", ""):
        prod = ""
    for cand in (desc, prod):
        if not cand or cand.lower() in _GENERIC_DESCRIPTIONS:
            continue
        if "." in cand and " " not in cand:      # 'PowerToys.Runner', 'Jellyfin.Server'
            if prod and prod != cand and prod.lower() not in _GENERIC_DESCRIPTIONS:
                return prod
            cand = cand.replace(".", " ")
        if len(cand) <= 32:
            return cand
    return tidy(stem_name) or stem_name


def friendly_name(exe: str, path: str) -> str:
    """Short app name for an exe (see clean_name). Cached per exe.
    A 'script:<Name>' path (runtimes, see get_foreground) returns <Name>."""
    if path.startswith("script:"):
        return path[7:]
    if exe in _names:
        return _names[exe]
    desc, prod = _version_strings(path) if path else ("", "")
    name = clean_name(desc, prod, exe)
    _names[exe] = name
    return name


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_NAME = "Screentime"


def _launch_command() -> str:
    from .paths import launch_args
    return subprocess.list2cmdline(launch_args("--minimized"))


def get_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            value, _ = winreg.QueryValueEx(k, _RUN_NAME)
    except OSError:
        return False
    # Only "on" when the entry starts this copy (a portable and an installed copy may coexist).
    def norm(s: str) -> str:
        return " ".join(str(s).replace('"', "").lower().split())
    return norm(value) == norm(_launch_command())


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, _RUN_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, _RUN_NAME)
            except OSError:
                pass
