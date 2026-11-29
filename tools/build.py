"""Build the Windows release files into dist/:

  dist/Screentime/                         the app folder (PyInstaller)
  dist/Screentime-Portable-<v>.zip         that folder + portable.txt (data stays in the folder)
  dist/Screentime-Setup-<v>.exe            per-user installer (needs Inno Setup 6; skipped if absent)

python tools/build.py            (CI runs this on every v* tag, see .github/workflows/release.yml)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from screentime.version import __version__  # noqa: E402

BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")
APP = os.path.join(DIST, "Screentime")

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Screentime'),
      StringStruct('FileDescription', 'Screentime'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'Screentime'),
      StringStruct('OriginalFilename', 'Screentime.exe'),
      StringStruct('ProductName', 'Screentime'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def make_icon(path: str) -> None:
    from screentime.__main__ import tray_image
    img = tray_image().resize((256, 256))
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def find_iscc() -> str | None:
    for p in (shutil.which("iscc"),
              r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
              r"C:\Program Files\Inno Setup 6\ISCC.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")):
        if p and os.path.exists(p):
            return p
    return None


def main() -> int:
    v = __version__
    nums = [int(x) for x in v.split(".")[:3]] + [0] * 4
    os.makedirs(BUILD, exist_ok=True)
    shutil.rmtree(APP, ignore_errors=True)
    ico = os.path.join(BUILD, "screentime.ico")
    make_icon(ico)
    vfile = os.path.join(BUILD, "version_info.txt")
    with open(vfile, "w", encoding="utf-8") as f:
        f.write(VERSION_INFO.format(t=tuple(nums[:4]), v=v))

    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--name", "Screentime", "--icon", ico, "--version-file", vfile,
        "--add-data", f"{os.path.join(ROOT, 'web')}{os.pathsep}web",
        "--collect-all", "uiautomation", "--collect-submodules", "pycaw",
        "--hidden-import", "comtypes.stream",
        # pywebview's optional back ends and other stuff we never import (keeps the app small)
        *[a for m in ("PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy", "gi", "cefpython3",
                      "numpy", "cryptography", "bcrypt", "tkinter", "charset_normalizer",
                      "requests", "pytest") for a in ("--exclude-module", m)],
        "--distpath", DIST, "--workpath", os.path.join(BUILD, "pyi"), "--specpath", BUILD,
        os.path.join(ROOT, "Screentime.pyw"),
    ], check=True, cwd=ROOT)

    # Portable zip: same folder plus the marker that keeps data next to the exe.
    zpath = os.path.join(DIST, f"Screentime-Portable-{v}.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _, files in os.walk(APP):
            for name in files:
                full = os.path.join(base, name)
                z.write(full, os.path.join("Screentime", os.path.relpath(full, APP)))
        z.writestr("Screentime/portable.txt",
                   "This file makes Screentime portable: its data is kept in the data folder here.\n")
    print("built", zpath)

    iscc = find_iscc()
    if not iscc:
        print("Inno Setup not found: skipped the installer")
        return 0
    subprocess.run([iscc, f"/DAppVersion={v}", f"/DSourceDir={APP}", f"/DIconFile={ico}",
                    f"/O{DIST}", os.path.join(ROOT, "installer", "screentime.iss")], check=True)
    print("built", os.path.join(DIST, f"Screentime-Setup-{v}.exe"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
