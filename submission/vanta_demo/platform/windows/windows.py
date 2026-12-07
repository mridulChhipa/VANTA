"""Find top-level windows and capture their pixels (for OCR)."""
from __future__ import annotations

from . import com  # noqa: F401  (DPI + COM setup first)

import ctypes
import re
from ctypes import wintypes
from dataclasses import dataclass

import psutil
import win32con
import win32gui
import win32process
import win32ui

_dwmapi = ctypes.windll.dwmapi
DWMWA_CLOAKED = 14
PW_RENDERFULLCONTENT = 0x00000002


@dataclass
class Window:
    hwnd: int
    title: str
    process: str
    pid: int
    rect: tuple[int, int, int, int]  # x, y, w, h in physical px
    minimized: bool


def _cloaked(hwnd: int) -> bool:
    val = wintypes.DWORD()
    _dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    return bool(val.value)


def list_windows() -> list[Window]:
    """Visible, uncloaked, titled top-level windows in z-order (topmost first)."""
    out: list[Window] = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or _cloaked(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title or win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        try:
            proc = psutil.Process(pid).name()
        except psutil.Error:
            proc = "?"
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        out.append(Window(hwnd, title, proc, pid, (l, t, r - l, b - t), bool(win32gui.IsIconic(hwnd))))
        return True

    win32gui.EnumWindows(cb, None)
    return out


def find_window(process: str, title_regex: str | None = None) -> Window | None:
    rx = re.compile(title_regex, re.I) if title_regex else None
    for w in list_windows():
        if w.process.lower() == process.lower() and (rx is None or rx.search(w.title)):
            return w
    return None


def capture_window(hwnd: int) -> tuple[bytes, int, int]:
    """BGRA pixels of the window, even when it is behind other windows (not when minimized)."""
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    mem_dc = mfc_dc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc_dc, w, h)
    mem_dc.SelectObject(bmp)
    try:
        ok = ctypes.windll.user32.PrintWindow(hwnd, mem_dc.GetSafeHdc(), PW_RENDERFULLCONTENT)
        if not ok:
            raise RuntimeError("PrintWindow failed")
        data = bmp.GetBitmapBits(True)  # BGRA, top-down
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        mem_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)
    return data, w, h
