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
    path: str   # full exe path ("" if unknown)
    title: str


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


_names: dict[str, str] = {}


def friendly_name(exe: str, path: str) -> str:
    """'Visual Studio Code' for Code.exe; falls back to the exe stem ('notepad'). Cached."""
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
