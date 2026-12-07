"""Process-wide Windows setup. Import this before comtypes, win32 or any window code.

- DPI: per-monitor v2, so every bbox is in physical pixels (otherwise Windows scales them silently).
- COM: multithreaded apartment. This CLI has no windows of its own; the HUD (B4) must keep UIA
  calls off its tkinter thread to avoid deadlocking on its own window.
"""
from __future__ import annotations

import ctypes
import os
import sys

# CUDA DLLs (cuBLAS, cuDNN) live in the conda env's Library\bin. `conda activate` puts that on PATH;
# do the same for this process only, so running the env's python.exe directly also finds them.
_env_bin = os.path.join(sys.prefix, "Library", "bin")
if os.path.isdir(_env_bin) and _env_bin.lower() not in os.environ.get("PATH", "").lower():
    os.environ["PATH"] = _env_bin + os.pathsep + os.environ.get("PATH", "")
    os.add_dll_directory(_env_bin)

_DPI_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(_DPI_PER_MONITOR_AWARE_V2)
except (AttributeError, OSError):
    pass

if "comtypes" not in sys.modules:
    sys.coinit_flags = 0  # COINIT_MULTITHREADED; read by comtypes on first import
