"""Pipeline self-test without a microphone: Windows' SAPI voice speaks the demo commands into WAV
files, then they run through wake word -> VAD endpointing -> STT -> router (dry run, nothing executes).

    python -m vanta_demo.voice.selftest [--stt local|groq]

A synthetic voice is not your voice: this proves the plumbing and measures latency, it does not
measure accuracy on Indian-accented English or Hinglish (that is the Phase 0 voice lab).
"""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401

import argparse
import time
import wave
from pathlib import Path

import numpy as np

from ..fastpath import intents
from ..fastpath.router import route

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "selftest"
COMMANDS = ["Open my courses folder.", "Set speaker volume to three percent.",
            "Open VS Code with the scrapers project.",
            "Type this into Claude Code: add retry logic to the scraper.",
            "Play lofi music on YouTube in Comet."]


def synth(text: str, path: Path) -> np.ndarray:
    import pyttsx3   # COM is already initialised (multithreaded) for this thread by com.py
    e = pyttsx3.init()
    e.setProperty("rate", 175)
    e.save_to_file(text, str(path))
    e.runAndWait()
    with wave.open(str(path)) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    n = int(len(x) * 16000 / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stt", choices=["local", "groq"], default="local")
    a = ap.parse_args()
    from . import stt as stt_mod
    from .listen import load_env
    from .vad import FRAME, StreamingVAD
    from .wake import WakeWord
    load_env()
    OUT.mkdir(parents=True, exist_ok=True)
    aliases = intents.load_aliases()

    wake_pcm = synth("Hey Jarvis.", OUT / "wake.wav")
    t = time.perf_counter()
    stt = stt_mod.load(a.stt)
    print(f"STT ready: {stt.__class__.__name__} in {(time.perf_counter() - t) * 1000:,.0f} ms (incl. warm-up)")
    import os, subprocess
    q = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True).stdout
    mine = [l.split(",")[1].strip() for l in q.splitlines() if l.split(",")[0].strip() == str(os.getpid())]
    print(f"VRAM used by this process: {mine[0] + ' MiB' if mine else 'n/a (driver hides per-process use)'}")
    ww, vad = WakeWord(), StreamingVAD()

    sil = np.zeros(8000, np.int16)
    x = np.concatenate([sil, wake_pcm, sil])
    scores, ms = [], []
    for i in range(0, len(x) - 1280, 1280):
        t = time.perf_counter()
        scores.append(ww.feed(x[i:i + 1280]))
        ms.append((time.perf_counter() - t) * 1000)
    print(f"wake word: best score {max(scores):.2f} (threshold 0.5) · {np.median(ms):.2f} ms per 80 ms block "
          f"(~{np.median(ms) / 80 * 100:.1f}% of one core)\n")

    print("speech end: where VAD found the end of speech, vs the WAV length (SAPI pads ~0.65 s of silence)")
    print(f"{'command':<62} {'speech end':>16} {'STT ms':>7}  transcript -> route")
    for cmd in COMMANDS:
        pcm = synth(cmd, OUT / "cmd.wav")
        y = np.concatenate([sil, pcm, np.zeros(16000, np.int16)])
        true_end = (len(sil) + len(pcm)) / 16000
        vad.reset()
        last_voice = None
        probs = vad.feed(y)
        for k, p in enumerate(probs):
            if p >= 0.5:
                last_voice = (k + 1) * FRAME / 16000
        audio = y[: int(((last_voice or true_end) + 0.2) * 16000)].astype(np.float32) / 32768.0
        tr = stt.transcribe(audio)
        r = route(tr.text, aliases)
        err = "–" if last_voice is None else f"{last_voice - len(sil) / 16000:.2f}/{true_end - len(sil) / 16000:.2f} s"
        print(f"{cmd:<62} {err:>16} {tr.ms:>7.0f}  “{tr.text}” -> {r.intent} {r.slots if r.intent != 'agent' else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
