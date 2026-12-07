"""Windows' built-in OCR (Windows.Media.Ocr). Runs fully on-device."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


@dataclass
class OcrLine:
    text: str
    bbox: tuple[int, int, int, int]  # x, y, w, h relative to the image


_engine = None


def engine() -> OcrEngine:
    global _engine
    if _engine is None:
        _engine = OcrEngine.try_create_from_user_profile_languages()
        if _engine is None:
            raise RuntimeError("no OCR language installed for the user profile")
    return _engine


def max_dim() -> int:
    return OcrEngine.max_image_dimension


async def _recognize(bgra: bytes, w: int, h: int):
    dw = DataWriter()
    dw.write_bytes(bgra)
    buf = dw.detach_buffer()
    bmp = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.BGRA8, w, h, BitmapAlphaMode.PREMULTIPLIED)
    return await engine().recognize_async(bmp)


def recognize(bgra: bytes, w: int, h: int) -> list[OcrLine]:
    res = asyncio.run(_recognize(bgra, w, h))
    lines: list[OcrLine] = []
    for ln in res.lines:
        rects = [wd.bounding_rect for wd in ln.words]
        if rects:
            x0 = min(r.x for r in rects); y0 = min(r.y for r in rects)
            x1 = max(r.x + r.width for r in rects); y1 = max(r.y + r.height for r in rects)
            bbox = (int(x0), int(y0), int(x1 - x0), int(y1 - y0))
        else:
            bbox = (0, 0, 0, 0)
        lines.append(OcrLine(ln.text, bbox))
    return lines
