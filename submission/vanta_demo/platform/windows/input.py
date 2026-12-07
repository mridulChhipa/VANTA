"""Focus a window and type Unicode text into it (A5). Never presses Enter."""
from __future__ import annotations

from . import com  # noqa: F401

import ctypes
import time
from ctypes import wintypes

import win32con
import win32gui

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_MENU = 0x12


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):  # only to size the union correctly
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", _MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(inputs: list[INPUT]) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    n = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if n != len(inputs):
        raise ctypes.WinError(ctypes.get_last_error())


def _key(vk=0, scan=0, flags=0) -> INPUT:
    return INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


VK_UNASSIGNED = 0xE8   # no app binds it; still counts as "last input" for the foreground lock


def _is_fg(hwnd: int, wait_s: float = 0.2) -> bool:
    for _ in range(int(wait_s / 0.01)):
        if win32gui.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.01)
    return win32gui.GetForegroundWindow() == hwnd


def focus(hwnd: int) -> bool:
    """Bring a window to the foreground without side effects on its keyboard state.

    Not an Alt tap: Alt puts many apps (Tk, Notepad, VS Code) into menu mode, and the next typed
    character is swallowed as a menu mnemonic (measured: "add" arrived as "dd").
    """
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    if win32gui.GetForegroundWindow() == hwnd:
        return True
    k32 = ctypes.windll.kernel32
    fg = win32gui.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = k32.GetCurrentThreadId()
    attached = bool(fg_thread) and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, fg_thread, False)
    if _is_fg(hwnd):
        return True
    _send([_key(VK_UNASSIGNED), _key(VK_UNASSIGNED, flags=KEYEVENTF_KEYUP)])
    user32.SetForegroundWindow(hwnd)
    return _is_fg(hwnd, 0.3)


def type_text(text: str) -> None:
    """Types text as Unicode key events into whatever has focus. Newlines are dropped (never 'Enter')."""
    events: list[INPUT] = []
    for ch in text.replace("\r", " ").replace("\n", " "):
        for unit in ch.encode("utf-16-le").decode("utf-16-le"):  # BMP chars; surrogates pass through
            code = ord(unit)
            events.append(_key(scan=code, flags=KEYEVENTF_UNICODE))
            events.append(_key(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    for i in range(0, len(events), 200):
        _send(events[i:i + 200])
