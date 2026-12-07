"""Render the edited demo video. Runs in the editing env:  D:\\envs\\video\\python.exe tools/video/render.py

Everything is local: frames stream ffmpeg -> numpy -> ffmpeg (NVENC); nothing is uploaded.
Per frame: blur all non-allowlisted text (union of the two nearest OCR samples, padded), blur the taskbar,
blur the whole screen during `full_blur` (Spotify), and draw the VANTA info panel over the frozen webcam box.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "video"
CFG = json.load(open(Path(__file__).with_name("edit.json"), encoding="utf-8"))
FF = r"D:\envs\video\Library\bin\ffmpeg.exe"
W, H, FPS = 1920, 1080, CFG["fps"]
CAM = (1469, 766, 422, 237)
HUD = (W - 520 - 24 - 8, 24 - 8, 520 + 16, 196 + 16)
TASKBAR_Y = 1020
PAD = 14
FONT = "C:/Windows/Fonts/segoeui.ttf"
BOLD = "C:/Windows/Fonts/segoeuib.ttf"
GREEN, BLUE, GREY, WHITE, BG = (127, 212, 154), (143, 168, 255), (155, 154, 148), (236, 236, 232), (22, 22, 26)

plan = json.load(open(D / "plan.json", encoding="utf-8"))
samples = {round(f["t"] * 2): f["blur"] for f in plan["frames"]}     # key = half-second index
_extra_path = D / "extra_blur.json"                                   # fed back by leakcheck.py
extra = np.array(json.load(open(_extra_path)) if _extra_path.exists() else np.zeros((0, 5)), dtype=float).reshape(-1, 5)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def wrap(draw, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=f) <= width:
            cur = test
        else:
            lines.append(cur); cur = w
    return lines + ([cur] if cur else [])


_panel_cache: dict = {}


def panel(cap: dict | None, done: bool) -> np.ndarray:
    key = (id(cap), done)
    if key in _panel_cache:
        return _panel_cache[key]
    x, y, w, h = CAM
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], outline=(60, 60, 68), width=2)
    if cap is None:
        d.text((18, 14), "VANTA", font=font(26, True), fill=WHITE)
        d.text((18, 56), "LOCAL", font=font(18, True), fill=GREEN)
        d.text((92, 56), "wake word · Whisper · OS calls", font=font(17), fill=WHITE)
        d.text((18, 88), "CLOUD", font=font(18, True), fill=BLUE)
        d.text((92, 88), "Gemini Flash-Lite, text only", font=font(17), fill=WHITE)
        d.text((18, 196), "No audio or screenshots leave the laptop", font=font(15), fill=GREY)
    else:
        col = GREEN if cap["path"] == "LOCAL" else BLUE
        d.text((18, 12), "YOU SAID", font=font(14, True), fill=GREY)
        yy = 32
        for ln in wrap(d, f"\u201c{cap['text']}\u201d", font(21), w - 36)[:3]:
            d.text((18, yy), ln, font=font(21), fill=WHITE); yy += 28
        badge = "LOCAL · fast path, no network" if cap["path"] == "LOCAL" else \
            f"CLOUD · Gemini agent · {cap.get('llm', 1)} LLM call{'s' if cap.get('llm', 1) > 1 else ''}"
        d.text((18, 132), badge, font=font(17, True), fill=col)
        if done:
            d.text((18, 160), f"{cap['ms'] / 1000:.2f} s", font=font(36, True), fill=WHITE)
            d.text((18 + d.textlength(f"{cap['ms'] / 1000:.2f} s ", font=font(36, True)), 176),
                   "end of speech \u2192 action", font=font(16), fill=GREY)
        else:
            d.text((18, 166), "working\u2026", font=font(24), fill=GREY)
    arr = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
    _panel_cache[key] = arr
    return arr


def card(lines: list[str]) -> np.ndarray:
    im = Image.new("RGB", (W, H), (14, 14, 18))
    d = ImageDraw.Draw(im)
    big, mid = font(120, True), font(44)
    tw = d.textlength(lines[0], font=big)
    d.text(((W - tw) / 2, 330), lines[0], font=big, fill=WHITE)
    y = 520
    for i, ln in enumerate(lines[1:]):
        f = mid if i == 0 else font(32)
        col = WHITE if i == 0 else GREY
        d.text(((W - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=col)
        y += 70 if i == 0 else 52
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def speed_badge(frame: np.ndarray) -> None:
    cv2.rectangle(frame, (24, 24), (24 + 150, 24 + 52), (26, 26, 30), -1)
    cv2.rectangle(frame, (24, 24), (24 + 150, 24 + 52), (90, 90, 100), 2)
    cv2.putText(frame, "2x speed", (38, 60), cv2.FONT_HERSHEY_DUPLEX, 0.9, (235, 235, 232), 1, cv2.LINE_AA)


def blur_mask(t: float) -> np.ndarray:
    m = np.zeros((H, W), np.uint8)
    full = any(a <= t <= b for a, b in CFG["full_blur"])
    if full:
        m[:TASKBAR_Y, :] = 255
    else:
        k = t * 2
        for idx in range(int(np.floor(k)) - 1, int(np.ceil(k)) + 2):
            for x, y, w, h in samples.get(idx, []):
                m[max(0, y - PAD):y + h + PAD, max(0, x - PAD):x + w + PAD] = 255
        if len(extra):
            for _, x, y, w, h in extra[np.abs(extra[:, 0] - t) <= 0.6].astype(int):
                m[max(0, y - PAD):y + h + PAD, max(0, x - PAD):x + w + PAD] = 255
    for a, b, x, y, w, h in CFG.get("region_blur", []):
        if a <= t <= b:
            m[y:y + h, x:x + w] = 255
    m[TASKBAR_Y:, :] = 255
    hx, hy, hw, hh = HUD
    m[hy:hy + hh, hx:hx + hw] = 0                         # the HUD is demo content: never blurred
    return m


def process(frame: np.ndarray, t: float, sped: bool) -> np.ndarray:
    small = cv2.resize(frame, (W // 16, H // 16), interpolation=cv2.INTER_AREA)
    blurred = cv2.resize(cv2.GaussianBlur(small, (5, 5), 0), (W, H), interpolation=cv2.INTER_LINEAR)
    m = blur_mask(t)
    out = np.where(m[..., None] > 0, blurred, frame)
    cap = None
    for c in CFG["captions"]:
        if c["said"] <= t:
            cap = c
    if cap is not None and t - cap["done"] > 12:          # fade back to the legend when idle
        cap = None
    x, y, w, h = CAM
    out[y:y + h, x:x + w] = panel(cap, cap is not None and t >= cap["done"])
    if sped:
        speed_badge(out)
    return out


def main() -> None:
    src = CFG["source"]
    vid_tmp, aud_tmp, final = D / "edit_video.mp4", D / "edit_audio.m4a", D / "VANTA_demo_edit.mp4"
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21",
                            "-pix_fmt", "yuv420p", str(vid_tmp)], stdin=subprocess.PIPE)
    t0, n_out = time.perf_counter(), 0
    for _ in range(3 * FPS):
        enc.stdin.write(card(CFG["title"]).tobytes()); n_out += 1
    fsz = W * H * 3
    for a, b, sp in CFG["segments"]:
        dec = subprocess.Popen([FF, "-v", "error", "-ss", f"{a}", "-to", f"{b}", "-i", src, "-vf", f"fps={FPS}",
                                "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
        i = 0
        while True:
            buf = dec.stdout.read(fsz)
            if len(buf) < fsz:
                break
            if sp == 1 or i % sp == 0:
                fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
                enc.stdin.write(process(fr, a + i / FPS, sp > 1).tobytes()); n_out += 1
            i += 1
        dec.wait()
        print(f"  segment {a:6.1f}-{b:6.1f} x{sp}: {i} frames in", flush=True)
    for _ in range(5 * FPS):
        enc.stdin.write(card(CFG["end"]).tobytes()); n_out += 1
    enc.stdin.close(); enc.wait()
    print(f"video: {n_out} frames ({n_out / FPS:.1f} s) in {time.perf_counter() - t0:.0f} s")

    # audio: same cuts, atempo for sped parts, silence under the cards, loudness-normalised
    parts, inputs = [], []
    filt = ["anullsrc=r=48000:cl=stereo,atrim=0:3[s0]"]
    for k, (a, b, sp) in enumerate(CFG["segments"]):
        chain = f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS" + (f",atempo={sp}" if sp > 1 else "") + f"[a{k}]"
        filt.append(chain); parts.append(f"[a{k}]")
    filt.append("anullsrc=r=48000:cl=stereo,atrim=0:5[s1]")
    filt.append("[s0]" + "".join(parts) + f"[s1]concat=n={len(parts) + 2}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[out]")
    subprocess.run([FF, "-v", "error", "-y", "-i", src, "-filter_complex", ";".join(filt), "-map", "[out]",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(aud_tmp)], check=True)
    subprocess.run([FF, "-v", "error", "-y", "-i", str(vid_tmp), "-i", str(aud_tmp), "-c", "copy", "-shortest",
                    "-movflags", "+faststart", str(final)], check=True)
    print("wrote", final)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
