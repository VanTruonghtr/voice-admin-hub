"""Lock-screen detection (Windows OpenInputDesktop) with explicit 64-bit ctypes signatures."""
from __future__ import annotations

import sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _user32.OpenInputDesktop.restype = wintypes.HANDLE
    _user32.SwitchDesktop.argtypes = [wintypes.HANDLE]
    _user32.SwitchDesktop.restype = wintypes.BOOL
    _user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    _user32.CloseDesktop.restype = wintypes.BOOL
else:
    _user32 = None


def is_locked() -> bool:
    if sys.platform != "win32" or _user32 is None:
        return False
    DESKTOP_SWITCHDESKTOP = 0x0100
    h = _user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not h:
        return True
    try:
        return not bool(_user32.SwitchDesktop(h))
    finally:
        _user32.CloseDesktop(h)
