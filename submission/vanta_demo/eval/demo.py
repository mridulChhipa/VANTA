"""B6: run demo tasks D1-D6 and print pass/fail with per-stage latency.

    python -m vanta_demo.eval.demo              # synthetic voice -> STT -> route -> act -> verify
    python -m vanta_demo.eval.demo --no-stt     # skip STT (text in), faster
    python -m vanta_demo.eval.demo --only D2,D5

Each task is checked through the cheapest real signal: the window appears, the volume reads back,
the player state changes, the typed text is exactly there. D6 types into a throwaway test window,
not your Claude Code session. D2 restores your speaker volume afterwards.

The STT column uses Windows' synthetic voice, so it measures latency and plumbing, not accuracy on
your accent. "End of speech -> action" adds the 500 ms endpointing silence a live mic would wait.
"""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..core.trace import Trace
from ..fastpath import intents
from ..fastpath.router import route
from ..platform.windows import audio, windows

ROOT = Path(__file__).resolve().parents[2]
ENDPOINT_MS = 500

TASKS = [
    ("D1", "Open my courses folder."),
    ("D2", "Set speaker volume to 3%."),
    ("D3", "Open VS Code with the scrapers project."),
    ("D4", "Play lofi music on YouTube in Comet."),
    ("D5", "Set the YouTube volume to 50%."),
    ("D6", "Type this into dictation test: add retry logic to the scraper."),
]

_TEST_WINDOW = r'''
import sys, tkinter as tk
out = sys.argv[1]
r = tk.Tk(); r.title("VANTA dictation test"); r.geometry("560x150+200+200")
tk.Label(r, anchor="w", fg="#555", text="Eval D6: VANTA will type here by itself. Please don't type. "
         "Closes in 9 s and checks the text.").pack(fill="x", padx=6, pady=4)
t = tk.Text(r, font=("Segoe UI", 12)); t.pack(fill="both", expand=True); t.focus_set()
def save():
    open(out, "w", encoding="utf-8").write(t.get("1.0", "end-1c")); r.destroy()
r.after(9000, save); r.mainloop()
'''


def wait_for(fn, timeout: float, every: float = 0.2):
    deadline = time.time() + timeout
    while time.time() < deadline:
        v = fn()
        if v:
            return v
        time.sleep(every)
    return None


def youtube_state():
    from ..agent import browser_tools as bt
    from ..browser import cdp
    from ..lab.probes import _MEDIA_JS
    for t in cdp.pages():
        if "youtube.com/watch" in t["url"]:
            with cdp.Session(t["webSocketDebuggerUrl"]) as s:
                st = s.eval(_MEDIA_JS)
                if st:
                    st["title"] = t["title"]
                    return st
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-stt", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):   # piped output on Windows defaults to cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    from ..voice.listen import Assistant, load_env
    load_env()
    only = {x.strip().upper() for x in a.only.split(",") if x.strip()}
    tasks = [t for t in TASKS if not only or t[0] in only]

    aliases = intents.load_aliases()
    aliases.setdefault("windows", {})["dictation test"] = {"title": "^VANTA dictation test$"}
    aliases.setdefault("dictate_targets", {})["dictation test"] = "dictation test"

    ns = argparse.Namespace(text="eval", dry_run=False, yes=False, no_hud=True, no_tts=True, silence_ms=500)
    asst = Assistant(ns, __import__("queue").Queue())
    asst.aliases = aliases
    asst.post = lambda **e: None
    from ..agent import loop as agent_loop
    asst.agent = agent_loop.handle

    stt = None
    if not a.no_stt:
        from ..voice import stt as stt_mod
        from ..voice.selftest import synth
        stt = stt_mod.load("local")
        (ROOT / "data" / "selftest").mkdir(parents=True, exist_ok=True)

    spk = audio.find_output(aliases["audio_devices"]["speaker"])
    spk_before = round(spk.EndpointVolume.GetMasterVolumeLevelScalar() * 100) if spk else None
    rows = []
    for tid, said in tasks:
        tr = Trace("eval")
        heard, stt_ms = said, 0.0
        if stt:
            pcm = synth(said, ROOT / "data" / "selftest" / f"{tid}.wav")
            res = stt.transcribe(pcm.astype("float32") / 32768.0)
            heard, stt_ms = res.text, res.ms
            if tid == "D6":   # the synthetic voice says the test window's name; keep the alias stable
                heard = re.sub(r"(?i)dictation[ -]?test", "dictation test", heard)
        t0 = time.perf_counter()
        tr.mark("speech_end", t0 - (ENDPOINT_MS + stt_ms) / 1000)
        tr.mark("endpoint", t0 - stt_ms / 1000)
        tr.mark("stt_done", t0)

        side = {}
        if tid == "D6":
            out = Path(tempfile.gettempdir()) / f"vanta_dictation_{os.getpid()}.txt"
            out.unlink(missing_ok=True)
            subprocess.Popen([sys.executable, "-c", _TEST_WINDOW, str(out)])
            wait_for(lambda: windows.find_window("python.exe", "^VANTA dictation test$")
                     or windows.find_window("pythonw.exe", "^VANTA dictation test$"), 5)
            side["out"] = out

        r = route(heard, aliases)
        rec = asst.handle(heard, tr)

        # ---- verify through the cheapest real signal
        ok, why = rec["ok"], rec["reply"]
        if tid == "D1":
            w = wait_for(lambda: windows.find_window("explorer.exe", "(?i)courses"), 4)
            ok, why = bool(w), "Explorer window titled Courses" if w else "no Courses window appeared"
        elif tid == "D2":
            got = round(spk.EndpointVolume.GetMasterVolumeLevelScalar() * 100) if spk else None
            ok, why = got == 3, f"speaker reads back {got}%"
        elif tid == "D3":
            w = wait_for(lambda: windows.find_window("Code.exe", "(?i)scraper"), 8)
            ok, why = bool(w), "VS Code window shows the project" if w else "no VS Code window with 'scraper' in its title"
        elif tid == "D4":
            st = wait_for(lambda: (lambda s: s if s and not s["paused"] else None)(youtube_state()), 6)
            ok = bool(st) and "lofi" in (st or {}).get("title", "").lower().replace("-", "").replace(" ", "")
            why = f'playing "{st["title"][:50]}"' if st else "no playing YouTube video"
        elif tid == "D5":
            st = youtube_state()
            ok, why = bool(st) and st["volume"] == 50, f'player volume {st["volume"] if st else "?"}'
        elif tid == "D6":
            txt = wait_for(lambda: side["out"].read_text(encoding="utf-8") if side["out"].exists() else None, 12)
            expect = "add retry logic to the scraper"
            ok = (txt or "").strip().lower() == expect
            why = f"test window holds {txt!r}" + ("" if ok else f", expected {expect!r}")
            side["out"].unlink(missing_ok=True)

        st = rec["stages_ms"]
        rows.append({"task": tid, "said": said, "heard": heard, "route": f'{"fast" if r.intent != "agent" else "agent"}:{r.intent}',
                     "pass": ok, "check": why, "stt_ms": round(stt_ms), "route_ms": st["route"], "action_ms": st["action"],
                     "speech_end_to_action_ms": st["speech_end_to_action"],
                     "tokens": f'{rec.get("tokens_in", "")}/{rec.get("tokens_out", "")}' if "tokens_in" in rec else ""})
        print(f'{tid} {"PASS" if ok else "FAIL"}  {rows[-1]["route"]:<20} stt {stt_ms:5.0f}  action {st["action"] or 0:7.0f}  '
              f'speech→action {st["speech_end_to_action"] or 0:7.0f} ms  {why}', flush=True)

    if spk and spk_before is not None and any(t[0] == "D2" for t in tasks):
        audio.set_volume(spk, spk_before)
        print(f"(restored speaker volume to {spk_before}%)")

    passed = sum(r["pass"] for r in rows)
    print(f"\n{passed}/{len(rows)} passed.")
    fast = [r["speech_end_to_action_ms"] for r in rows if r["route"].startswith("fast")]
    if fast:
        print(f"Fast path, end of speech → action: max {max(fast):,.0f} ms (target ≤ 1,500)")
    out = ROOT / "data" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"demo_{time.strftime('%Y%m%d-%H%M%S')}.json"
    p.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {p}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
