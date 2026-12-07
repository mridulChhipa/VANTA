"""Plan the demo-video edit from local analysis only (no frames are ever viewed or uploaded).

Inputs (all in data/video/, gitignored): ocr.json (Windows OCR, 2 fps), transcript.json (local Whisper),
take_traces.json (VANTA traces aligned to the recording). Output: data/video/plan.json.

Blur policy: blur EVERY on-screen text line by default, except
  * the VANTA HUD and the webcam overlay (known fixed rectangles),
  * a short allowlist of demo phrases (window titles, the dictated text, the demo's YouTube titles).
The taskbar strip is always blurred. Spotify, when detected, is blurred as a whole window region.
Prints counts and allowlisted (non-private) text only.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "video"
W, H = 1920, 1080
HUD = (W - 520 - 24 - 8, 24 - 8, 520 + 16, 196 + 16)          # x, y, w, h (+8 px margin)
CAM = (1469, 766, 422, 237)
TASKBAR_Y = 1020                                                # maximised windows end at 1029 -> work area 1020

KEEP_EXACT = {"courses", "scrapers", "claude code", "visual studio code", "youtube", "vanta"}
KEEP_CONTAINS = [r"hello world", r"add a feature to the scrapers agent", r"add retry logic to the scraper",
                 r"\blo-?fi\b", r"\bakon\b", r"right now \(na na na\)", r"visual studio code$", r"- youtube$"]
SPOTIFY = [r"^your library$", r"^spotify", r"liked songs", r"made for you", r"recently played", r"^premium$",
           r"create playlist", r"what do you want to play", r"now playing view", r"^browse$", r"podcasts",
           r"show all$", r"^playlists$", r"^artists$", r"^albums$"]


def inside(b, r, frac=0.6) -> bool:
    x, y, w, h = b
    rx, ry, rw, rh = r
    ix = max(0, min(x + w, rx + rw) - max(x, rx))
    iy = max(0, min(y + h, ry + rh) - max(y, ry))
    return w * h > 0 and ix * iy >= frac * w * h


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s()\-$]", " ", s.lower())).strip()


def main() -> None:
    frames = json.load(open(D / "ocr.json", encoding="utf-8"))
    out, kept, stats, spot = [], Counter(), Counter(), []
    for f in frames:
        blur, nspot, spot_boxes = [], 0, []
        for ln in f["lines"]:
            b, t = ln["bbox"], norm(ln["text"])
            if not t or b[2] * b[3] == 0:
                continue
            if inside(b, HUD) or inside(b, CAM):
                stats["hud/webcam (kept)"] += 1
                continue
            if any(re.search(p, t) for p in SPOTIFY):
                nspot += 1
                spot_boxes.append(b)
            if b[1] >= TASKBAR_Y:
                stats["taskbar (strip blurred)"] += 1
                continue
            if t in KEEP_EXACT or any(re.search(p, t) for p in KEEP_CONTAINS):
                kept[ln["text"].strip()[:70]] += 1
                stats["allowlisted (kept)"] += 1
                continue
            blur.append(b)
            stats["blurred"] += 1
        sp = None
        if nspot >= 2:
            xs = [b[0] for b in spot_boxes] + [b[0] + b[2] for b in spot_boxes]
            ys = [b[1] for b in spot_boxes] + [b[1] + b[3] for b in spot_boxes]
            sp = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
            spot.append((f["t"], sp))
        out.append({"t": f["t"], "blur": blur, "spotify_markers": nspot, "spotify_extent": sp})

    words = [w for s in json.load(open(D / "transcript.json", encoding="utf-8")) for w in s["words"]]
    gaps = [(round(a["e"], 1), round(b["s"], 1)) for a, b in zip(words, words[1:]) if b["s"] - a["e"] >= 4.0]
    wake = [round(w["s"], 1) for w in words if re.search(r"jarvis", w["w"], re.I)]
    json.dump({"frames": out, "gaps": gaps, "wake_at": wake}, open(D / "plan.json", "w", encoding="utf-8"))

    print("text lines:", dict(stats))
    print(f"lines blurred per frame: median {sorted(len(f['blur']) for f in out)[len(out) // 2]}, "
          f"max {max(len(f['blur']) for f in out)}")
    print("allowlisted demo text kept (distinct):")
    for k, v in kept.most_common(25):
        print(f"   {v:4}x  {k}")
    if spot:
        ts = [t for t, _ in spot]
        print(f"Spotify detected in {len(spot)} frames, t={ts[0]}..{ts[-1]} s; "
              f"marker extent x {min(s[0] for _, s in spot)}..{max(s[0] + s[2] for _, s in spot)}, "
              f"y {min(s[1] for _, s in spot)}..{max(s[1] + s[3] for _, s in spot)}")
        runs, start, prev = [], ts[0], ts[0]
        for t in ts[1:]:
            if t - prev > 1.0:
                runs.append((start, prev)); start = t
            prev = t
        runs.append((start, prev))
        print("Spotify visible during:", runs)
    else:
        print("Spotify: not detected by its interface text")
    print("silences >= 4 s (s):", gaps)
    print("'Jarvis' heard at (s):", wake)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
