"""App icons as PNG data URLs, extracted from the exe and cached on disk."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import io
import os
from ctypes import wintypes

_mem: dict[str, str] = {}


def _extract_png(path: str, size: int) -> bytes | None:
    import win32con
    import win32gui
    import win32ui
    from PIL import Image

    hicons = (wintypes.HICON * 1)()
    ids = (wintypes.UINT * 1)()
    n = ctypes.windll.user32.PrivateExtractIconsW(path, 0, size, size, hicons, ids, 1, 0)
    if n < 1 or not hicons[0]:
        return None
    hicon = hicons[0]
    screen = win32gui.GetDC(0)
    try:
        hdc = win32ui.CreateDCFromHandle(screen)
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(hdc, size, size)
        mdc = hdc.CreateCompatibleDC()
        mdc.SelectObject(bmp)
        win32gui.DrawIconEx(mdc.GetSafeHdc(), 0, 0, hicon, size, size, 0, None, win32con.DI_NORMAL)
        img = Image.frombuffer("RGBA", (size, size), bmp.GetBitmapBits(True), "raw", "BGRA", 0, 1)
        mdc.DeleteDC()
        win32gui.DeleteObject(bmp.GetHandle())
    finally:
        win32gui.ReleaseDC(0, screen)
        win32gui.DestroyIcon(hicon)
    if img.getextrema()[3][1] == 0:  # fully transparent: icon without alpha channel
        return None
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def icon_data_url(path: str | None, cache_dir: str, size: int = 64) -> str:
    """'data:image/png;base64,...' for the exe at path, or '' if unavailable. Never raises."""
    if not path:
        return ""
    if path in _mem:
        return _mem[path]
    url = ""
    try:
        os.makedirs(cache_dir, exist_ok=True)
        key = hashlib.sha1(f"{path}|{size}".lower().encode()).hexdigest()[:16]
        file = os.path.join(cache_dir, key + ".png")
        data = None
        if os.path.exists(file):
            with open(file, "rb") as f:
                data = f.read()
        elif os.path.exists(path):
            data = _extract_png(path, size)
            if data:
                with open(file, "wb") as f:
                    f.write(data)
        if data:
            url = "data:image/png;base64," + base64.b64encode(data).decode()
    except Exception:
        url = ""
    _mem[path] = url
    return url
