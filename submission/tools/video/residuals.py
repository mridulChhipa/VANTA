"""Find readable text left in areas that should be blurred (positions only). Demo env:
    D:\envs\vanta-submit\python.exe tools/video/residuals.py [rate]"""
import json, subprocess, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
from vanta_demo.platform.windows import ocr
import analyse as A, blur_plan as BP
from leakcheck import out_to_src
FF = r"D:\envs\video\Library\bin\ffmpeg.exe"; W, H = 1920, 1080
RATE = float(sys.argv[1]) if len(sys.argv) > 1 else 4


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ssids = [s.lower() for s in BP.wifi_names()]
    p = subprocess.Popen([FF, "-v", "error", "-i", str(ROOT / "data/video/VANTA_demo_edit.mp4"), "-vf", f"fps={RATE}",
                          "-f", "rawvideo", "-pix_fmt", "bgra", "-"], stdout=subprocess.PIPE)
    g, i = defaultdict(list), 0
    while True:
        buf = p.stdout.read(W * H * 4)
        if len(buf) < W * H * 4: break
        T = i / RATE; i += 1; t = out_to_src(T)
        if t is None or T < 3: continue
        for ln in ocr.recognize(buf, W, H):
            bb, s = ln.bbox, ln.text.lower()
            if len(A.norm(s)) < 4 or A.inside(bb, A.HUD) or A.inside(bb, A.CAM): continue
            tag = ("wifi" if any(x in s for x in ssids) else
                   "scrapers" if 83 <= t <= 90 and bb[0] < 470 and 40 < bb[1] < 1010 else
                   "courses" if 33 <= t <= 44 and A.inside(bb, BP.EXPLORER_RECT) and A.norm(s) != "courses" else
                   "main comet" if 103 <= t <= 109.2 and bb[1] < 1020 else None)
            if tag: g[tag].append((round(t, 2), bb))
    json.dump(g, open(ROOT / "data/video/residuals.json", "w"))
    print(f"scanned {i} frames at {RATE} fps")
    for tag, v in g.items():
        ts = [t for t, _ in v]
        print(f"{tag:<10} {len(v):3} lines; src t {min(ts)}..{max(ts)}; region x {min(b[0] for _, b in v)}..{max(b[0]+b[2] for _, b in v)} "
              f"y {min(b[1] for _, b in v)}..{max(b[1]+b[3] for _, b in v)}")
        if tag in ("wifi", "scrapers"): print("    ", v[:10])
    if not g: print("no readable text in any blurred area")


if __name__ == "__main__":
    main()
