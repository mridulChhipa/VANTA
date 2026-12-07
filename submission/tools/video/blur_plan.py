"""Targeted blur plan (v2), from local OCR only. Run in the demo env (uses VANTA's redaction rules):
    D:\\envs\\vanta-submit\\python.exe tools/video/blur_plan.py

Rules (the user's choices):
  1. main Comet profile visible (incl. Spotify)   -> whole screen   (edit.json "full_blur")
  2. Scrapers VS Code visible                     -> its Explorer file-tree panel only
  3. anywhere                                     -> lines VANTA's redactor flags (email, keys, phone, card,
                                                     PAN, Aadhaar, OTP) and the user's Wi-Fi names
  4. Courses Explorer window                      -> its file/folder names (title "Courses" stays)
  5. Windows taskbar                              -> always (render.py)
Prints only counts and rectangles, never the text.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
import analyse as A  # noqa: E402
from vanta_demo.core import redact  # noqa: E402

D = ROOT / "data" / "video"
SCRAPERS_T = (84.0, 89.0)
EXPLORER_T = (34.0, 43.0)
EXPLORER_RECT = (0, 179, 1600, 1020 - 179)


def wifi_names() -> list[str]:
    """SSIDs from the Perception Lab's O1 captures (local, gitignored)."""
    names = set()
    for f in glob.glob(str(ROOT / "data" / "captures" / "*" / "results.json")):
        for scn in json.load(open(f, encoding="utf-8")).values():
            for o in scn.get("observations", []):
                if o.get("channel") == "O1" and o.get("variant") == "json":
                    w = json.loads(o["llm_text"]).get("wifi") or {}
                    names.update(n for n in (w.get("visible") or []) + [w.get("connected") or ""] if n)
    return sorted(names, key=len, reverse=True)


def email_parts() -> list[str]:
    """Distinctive pieces of the user's own address, matched locally only (OCR often splits emails)."""
    v = os.environ.get("VANTA_BLUR_EMAIL", "")
    local = v.split("@")[0].lower()
    return [x for x in re.split(r"[._\d]+", local) if len(x) >= 4] + ([local] if local else [])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    frames = json.load(open(D / "ocr.json", encoding="utf-8"))
    ssids = [n.lower() for n in wifi_names()]
    mine = email_parts()
    stats = Counter()

    # Scrapers file-tree panel: the left column of text while Scrapers is on screen
    left = [l["bbox"] for f in frames if SCRAPERS_T[0] <= f["t"] <= SCRAPERS_T[1]
            for l in f["lines"] if l["bbox"][0] < 450 and 40 < l["bbox"][1] < 1000]
    if left:
        x1 = 465                                    # measured: sidebar text ends <= ~430, editor starts ~475
        y0 = max(30, min(b[1] for b in left) - 10)
        panel = (48, y0, x1 - 48, 1000 - y0)
    else:
        panel = (48, 70, 300, 930)
    print(f"Scrapers file-tree panel: x 48..{panel[0] + panel[2]}, y {panel[1]}..{panel[1] + panel[3]} "
          f"(from {len(left)} text lines)")

    out = []
    for f in frames:
        t, boxes = f["t"], []
        if SCRAPERS_T[0] <= t <= SCRAPERS_T[1]:
            boxes.append(list(panel)); stats["scrapers panel"] += 1
        for ln in f["lines"]:
            b, raw = ln["bbox"], ln["text"]
            if A.inside(b, A.HUD):
                continue
            low = raw.lower()
            if redact.redact_text(raw) != raw or re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", raw)                or re.search(r"@\s*(gmail|outlook|yahoo|hotmail|icloud|proton)", low) or any(m in low for m in mine):
                boxes.append(b); stats["redaction rule (email/key/phone/...)"] += 1
            elif any(s in low for s in ssids):
                boxes.append(b); stats["wifi name"] += 1
            elif EXPLORER_T[0] <= t <= EXPLORER_T[1] and A.inside(b, EXPLORER_RECT) and A.norm(raw) != "courses":
                boxes.append(b); stats["courses explorer names"] += 1
        out.append({"t": t, "blur": boxes})
    json.dump({"frames": out}, open(D / "plan.json", "w", encoding="utf-8"))
    print("blur boxes by rule:", dict(stats), f"| wifi names known: {len(ssids)} | email parts: {len(mine)}")
    print(f"frames with any targeted blur: {sum(1 for f in out if f['blur'])} of {len(out)}")


if __name__ == "__main__":
    main()
