"""Updates from GitHub releases (REPO in version.py).

check()  -> asks the GitHub API for the latest release, compares versions.
apply()  -> downloads the right asset and hands over to a small script that waits for
            Screentime to exit, installs the new version, and starts it again.
   installed copy: runs  Screentime-Setup-<v>.exe /VERYSILENT  (per-user install, no admin)
   portable copy : unzips Screentime-Portable-<v>.zip over the app folder (data\\ is kept)
Running from source can only check; update with git pull.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.request
import zipfile

from . import paths
from .version import REPO, __version__

API = f"https://api.github.com/repos/{REPO}/releases/latest"
UA = {"User-Agent": "Screentime-Updater", "Accept": "application/vnd.github+json"}


def parse_version(s: str) -> tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3). Anything after the numbers is ignored."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", (s or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def asset_kind() -> str:
    return "Portable" if paths.mode() == "portable" else "Setup"


def pick_asset(release: dict, kind: str) -> dict | None:
    for a in release.get("assets", []):
        name = a.get("name", "")
        if kind == "Setup" and name.startswith("Screentime-Setup") and name.endswith(".exe"):
            return a
        if kind == "Portable" and name.startswith("Screentime-Portable") and name.endswith(".zip"):
            return a
    return None


def check(timeout: float = 10.0) -> dict:
    """{current, latest, available, can_apply, notes, url, error}. Never raises."""
    out = {"current": __version__, "latest": None, "available": False,
           "can_apply": False, "notes": "", "url": f"https://github.com/{REPO}/releases", "error": None}
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=UA), timeout=timeout) as r:
            rel = json.load(r)
    except Exception as e:  # offline, no releases yet (404), rate limit...
        out["error"] = str(e)
        return out
    tag = rel.get("tag_name") or ""
    out["latest"] = tag.lstrip("v")
    out["notes"] = (rel.get("body") or "")[:2000]
    out["url"] = rel.get("html_url") or out["url"]
    out["available"] = is_newer(tag)
    out["can_apply"] = out["available"] and paths.FROZEN and pick_asset(rel, asset_kind()) is not None
    out["_release"] = rel
    return out


def _download(url: str, dest: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)


_WAIT = r"""@echo off
rem Wait (up to ~30 s) for Screentime to exit, then force it. Full paths: PATH may hold other tools.
set S=%SystemRoot%\System32
set n=0
:wait
"%S%\tasklist.exe" /fi "imagename eq {exe}" /nh 2>nul | "%S%\find.exe" /i "{exe}" >nul || goto go
set /a n+=1
if %n% geq 30 goto force
"%S%\PING.EXE" -n 2 127.0.0.1 >nul
goto wait
:force
"%S%\taskkill.exe" /f /im "{exe}" >nul 2>&1
"%S%\PING.EXE" -n 3 127.0.0.1 >nul
:go
"""


def apply(info: dict | None = None) -> str:
    """Download and start the update. Returns '' on success (caller should then quit
    Screentime), else an error message."""
    if not paths.FROZEN:
        return "Running from source: update with git pull."
    info = info or check()
    rel = info.get("_release")
    if not info.get("available") or not rel:
        return info.get("error") or "No update available."
    asset = pick_asset(rel, asset_kind())
    if not asset:
        return "The release has no file for this kind of install."
    work = tempfile.mkdtemp(prefix="screentime-update-")
    file = os.path.join(work, asset["name"])
    try:
        _download(asset["browser_download_url"], file)
    except Exception as e:
        return f"Download failed: {e}"

    exe = os.path.basename(paths.launch_args()[0])
    script = _WAIT.format(exe=exe)
    if asset_kind() == "Setup":
        # The installer starts Screentime again when it finishes.
        script += f'"{file}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-\r\n'
    else:
        new = os.path.join(work, "new")
        try:
            with zipfile.ZipFile(file) as z:
                z.extractall(new)
        except Exception as e:
            return f"Could not unpack the update: {e}"
        src = new
        inner = os.path.join(new, "Screentime")  # zip holds a Screentime\ folder
        if os.path.isdir(inner):
            src = inner
        app = paths.APP_DIR
        script += (f'"%S%\\robocopy.exe" "{src}" "{app}" /E /XD data /XF portable.txt '
                   f'/NFL /NDL /NJH /NJS /NP >nul\r\n'
                   f'start "" "{os.path.join(app, exe)}"\r\n')
    script += f'rmdir /s /q "{work}" >nul 2>&1\r\n'  # also deletes this script; harmless at the end
    bat = os.path.join(tempfile.gettempdir(), "screentime-update.cmd")
    with open(bat, "w", encoding="mbcs", errors="replace", newline="") as f:
        f.write(script.replace("\r\n", "\n").replace("\n", "\r\n"))
    subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe"),
                      "/c", bat], cwd=tempfile.gettempdir(),
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    return ""
