"""OCR the EDITED video and feed any readable non-demo text back into the blur list (closed loop).

    D:\\envs\\vanta-submit\\python.exe tools/video/leakcheck.py      (needs Windows OCR from the demo env)

Prints counts and positions only, never the text. Appends to data/video/extra_blur.json as
[source_time, x, y, w, h], which render.py blurs for +-0.6 s around that moment.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
import analyse as A  # noqa: E402
from vanta_demo.platform.windows import ocr  # noqa: E402

D = ROOT / "data" / "video"
CFG = json.load(open(HERE / "edit.json", encoding="utf-8"))
FF = r"D:\envs\video\Library\bin\ffmpeg.exe"
W, H, RATE = 1920, 1080, 4
TITLE_S, END_S = 3.0, 5.0
BADGE = (24, 24, 150, 52)


def out_to_src(T: float) -> float | None:
    t = T - TITLE_S
    for a, b, sp in CFG["segments"]:
        d = (b - a) / sp
        if t < d:
            return a + max(0.0, t) * sp
        t -= d
    return None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    total = TITLE_S + sum((b - a) / sp for a, b, sp in CFG["segments"])
    p = subprocess.Popen([FF, "-v", "error", "-i", str(D / "VANTA_demo_edit.mp4"), "-vf", f"fps={RATE}",
                          "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
    extra_path = D / "extra_blur.json"
    extra = json.load(open(extra_path)) if extra_path.exists() else []
    n, found, secs = 0, 0, set()
    while True:
        buf = p.stdout.read(W * H * 4)
        if len(buf) < W * H * 4:
            break
        T = n / RATE; n += 1
        if T < TITLE_S or T >= total:
            continue
        src = out_to_src(T)
        for ln in ocr.recognize(buf, W, H):
            b, s = ln.bbox, A.norm(ln.text)
            if len(s) < 3 or A.inside(b, A.HUD) or A.inside(b, A.CAM) or A.inside(b, BADGE):
                continue
            if s in A.KEEP_EXACT or any(re.search(x, s) for x in A.KEEP_CONTAINS):
                continue
            extra.append([round(src, 2), *b]); found += 1; secs.add(int(T))
    json.dump(extra, open(extra_path, "w"))
    print(f"OCR'd {n} frames of the edit: {found} readable non-demo lines in {len(secs)} distinct seconds; "
          f"blur list now {len(extra)} extra boxes")


if __name__ == "__main__":
    main()
