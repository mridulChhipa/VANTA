"""Per-device output volume through Core Audio (pycaw). A2: exact and verifiable, no UI.

Measured: pycaw's GetAllDevices() walks all ~34 endpoints in every state (~490 ms here), so we ask
Core Audio for ACTIVE render endpoints only and cache them; a cache miss re-enumerates once.
"""
from __future__ import annotations

from . import com  # noqa: F401

import warnings

warnings.filterwarnings("ignore", module="pycaw")
from pycaw.utils import AudioUtilities  # noqa: E402

E_RENDER = 0
DEVICE_STATE_ACTIVE = 0x1
_cache: list | None = None


def outputs(refresh: bool = False) -> list:
    global _cache
    if _cache is None or refresh:
        coll = AudioUtilities.GetDeviceEnumerator().EnumAudioEndpoints(E_RENDER, DEVICE_STATE_ACTIVE)
        _cache = [AudioUtilities.CreateDevice(coll.Item(i)) for i in range(coll.GetCount())]
    return _cache


def find_output(name_substring: str):
    want = name_substring.lower()
    for refresh in (False, True):
        matches = [d for d in outputs(refresh) if want in (d.FriendlyName or "").lower()]
        if matches:
            return matches[0]
    return None


def set_volume(device, percent: int) -> int:
    """Sets the device's master volume; returns the value read back (verification)."""
    percent = max(0, min(100, int(percent)))
    ev = device.EndpointVolume
    ev.SetMasterVolumeLevelScalar(percent / 100.0, None)
    if percent > 0:
        ev.SetMute(0, None)
    return round(ev.GetMasterVolumeLevelScalar() * 100)
