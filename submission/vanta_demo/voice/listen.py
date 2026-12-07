"""B3 voice fast path + B4 HUD.

    python -m vanta_demo.voice.listen                    # say "hey jarvis", then a command
    python -m vanta_demo.voice.listen --text "set speaker volume to 3%" [--dry-run]
    python -m vanta_demo.voice.listen --devices          # list mics and output devices

Pipeline: mic (16 kHz) -> openWakeWord -> Silero VAD endpointing -> faster-whisper (GPU) -> rules
router -> direct OS call -> SAPI talk-back (mic muted while it speaks). After a command, an 8 s
follow-up window accepts another command without the wake word. Every command leaves a trace in
data/traces/. Commands the rules don't match go to the agent path (B5).
"""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401

import argparse
import sys
import collections
import os
import queue
import re
import threading
import time
from pathlib import Path

import numpy as np
import psutil

from ..core.trace import Trace
from ..fastpath import intents
from ..fastpath.router import route

ROOT = Path(__file__).resolve().parents[2]
SR = 16000
BLOCK = 1280          # 80 ms
FOLLOWUP_S = 8.0
NO_SPEECH_S = 5.0
MAX_UTTERANCE_S = 12.0


def load_env() -> None:
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), os.path.expandvars(v.strip().strip('"')))


def fmt_timing(st: dict) -> str:
    def f(k):
        v = st.get(k)
        return "–" if v is None else f"{v:,.0f}"
    return (f"endpoint {f('endpoint_wait')} · stt {f('stt')} · route {f('route')} · action {f('action')} ms\n"
            f"end of speech → action: {f('speech_end_to_action')} ms")


class Assistant:
    def __init__(self, args, events: "queue.Queue[dict]"):
        self.args = args
        self.events = events
        self.aliases = intents.load_aliases()
        from .tts import Speaker
        self.speaker = Speaker(enabled=not args.no_tts)
        self.stt = None
        self.agent = None          # B5 plugs in here

    def post(self, **e):
        self.events.put(e)
        if self.args.no_hud:
            msg = " | ".join(f"{k}={v}" for k, v in e.items() if k not in ("color", "ok"))
            print(msg.replace("\n", " · "))

    # ------------------------------------------------------------------ one command
    def handle(self, text: str, tr: Trace) -> dict:
        r = route(text, self.aliases)
        tr.mark("route_done")
        path = "FAST" if r.intent != "agent" else "AGENT"
        self.post(transcript=text, route=f"{path} · {r.intent} {r.slots if path == 'FAST' else ''}".strip())
        if r.intent == "agent" and self.agent is not None:
            res = self.agent(text, tr, self)
        else:
            res = intents.run(r, self.aliases, dry_run=self.args.dry_run)
        tr.mark("action_done")
        self.speaker.say(res.say)
        tr.data.update({"transcript": text, "route": path, "intent": r.intent, "slots": r.slots,
                        "ok": res.ok, "reply": res.say, "detail": res.detail, "dry_run": self.args.dry_run})
        rec = tr.save()
        timing = fmt_timing(rec["stages_ms"])
        if "tokens_in" in tr.data:
            timing += f" · tokens {tr.data['tokens_in']:,} in / {tr.data['tokens_out']:,} out · " \
                      f"{len(tr.data.get('agent_steps', []))} LLM steps"
        self.post(timing=timing, reply=res.say, ok=res.ok)
        return rec

    # ------------------------------------------------------------------ safety gate
    def confirm(self, question: str) -> bool:
        """Spoken yes/no before risky actions. In --text mode only --yes approves."""
        self.post(state="? confirm", color="#f0c674", reply=question)
        if self.args.text is not None:
            print(f"[confirm] {question} -> {'yes (--yes)' if self.args.yes else 'no (pass --yes to approve)'}")
            return bool(self.args.yes)
        self.speaker.say(question + " Say yes or no.")
        while self.speaker.mic_muted():
            time.sleep(0.05)
        heard = self.record_utterance(timeout_s=6.0)
        yes = bool(heard) and bool(re.search(r"\b(yes|yeah|yep|haan|ha|han|confirm|do it|go ahead|sure|ok|okay)\b",
                                             heard.lower())) and not re.search(r"\b(no|nahi|nahin|don't|stop|cancel)\b", heard.lower())
        self.post(transcript=heard or "(nothing heard)", reply="Confirmed." if yes else "Cancelled.", ok=yes)
        return yes

    def record_utterance(self, timeout_s: float) -> str:
        """Capture one utterance from the live mic stream (used inside the audio thread)."""
        from .vad import FRAME
        blocks, vad = self._blocks, self._vad
        while not blocks.empty():
            blocks.get_nowait()                       # drop audio captured while we were speaking
        vad.reset()
        buf, first, last = [], None, None
        deadline = time.perf_counter() + timeout_s
        while time.perf_counter() < deadline:
            try:
                pcm, t_end = blocks.get(timeout=0.5)
            except queue.Empty:
                continue
            buf.append(pcm)
            probs = vad.feed(pcm)
            for i, p in enumerate(probs):
                if p >= 0.5:
                    first = len(buf) - 1 if first is None else first
                    last = t_end - (len(probs) - 1 - i) * FRAME / SR
            if last is not None and (t_end - last) * 1000 >= self.args.silence_ms:
                break
        if first is None:
            return ""
        audio = np.concatenate(buf[max(0, first - 3):]).astype(np.float32) / 32768.0
        return self.stt.transcribe(audio).text

    def run_text(self, text: str) -> dict:
        tr = Trace("text")
        now = tr.mark("speech_end")
        tr.mark("endpoint", now)
        tr.mark("stt_done", now)
        return self.handle(text, tr)

    # ------------------------------------------------------------------ audio loop
    def audio_loop(self, stop: threading.Event) -> None:
        import comtypes
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)   # pycaw / UIA / win32 calls on this thread
        import sounddevice as sd
        from . import stt as stt_mod
        from .vad import FRAME, StreamingVAD
        from .wake import WakeWord

        self.post(state="loading models…")
        self.stt = stt_mod.load(self.args.stt)
        wake, vad = WakeWord(self.args.threshold), StreamingVAD()
        blocks: "queue.Queue[tuple[np.ndarray, float]]" = queue.Queue()
        self._blocks, self._vad = blocks, vad          # shared with record_utterance() for confirmations

        def cb(indata, frames, t, status):
            blocks.put((indata[:, 0].copy(), time.perf_counter()))

        state, deadline, buf, first_voiced, last_voice = "idle", 0.0, [], None, None
        mic_name = sd.query_devices(self.args.mic if self.args.mic is not None else sd.default.device[0])["name"]
        from ..platform.windows import audio as win_audio
        win_audio.outputs()                                   # warm the device cache before the first command
        proc = psutil.Process()
        proc.cpu_percent(None)
        last_sys = 0.0
        idle_msg = 'idle · say "hey jarvis"'
        self.post(state=idle_msg, color="#9b9a94")
        with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=BLOCK, device=self.args.mic, callback=cb):
            while not stop.is_set():
                try:
                    pcm, t_end = blocks.get(timeout=0.5)
                except queue.Empty:
                    continue
                now = time.perf_counter()
                if now - last_sys > 2:
                    last_sys = now
                    mem = proc.memory_info().rss / 2**20
                    self.post(sys=f"CPU {proc.cpu_percent(None) / psutil.cpu_count():.1f}% · RAM {mem:,.0f} MB · "
                                  f"STT {self.stt.__class__.__name__} · mic {mic_name[:28]}")
                if self.speaker.mic_muted():          # don't hear ourselves (no AEC tonight)
                    if state == "followup":
                        deadline = now + FOLLOWUP_S
                    continue

                if state == "idle":
                    if wake.feed(pcm) >= self.args.threshold:
                        wake.reset(); vad.reset()
                        state, deadline, buf, first_voiced, last_voice = "listen", now + NO_SPEECH_S, [], None, None
                        self.post(state="● listening", color="#7fd49a", transcript="", reply="")
                    continue

                # listen / followup: collect audio, endpoint with VAD
                buf.append(pcm)
                probs = vad.feed(pcm)
                for i, p in enumerate(probs):
                    if p >= 0.5:
                        if first_voiced is None:
                            first_voiced = len(buf) - 1
                        # end time of this voiced 512-sample frame
                        last_voice = t_end - (len(probs) - 1 - i) * FRAME / SR
                if first_voiced is None:
                    if now > deadline:
                        state = "idle"
                        wake.reset()
                        self.post(state=idle_msg, color="#9b9a94")
                    continue
                silence_ms = (t_end - last_voice) * 1000
                too_long = len(buf) * BLOCK / SR > MAX_UTTERANCE_S
                if silence_ms < self.args.silence_ms and not too_long:
                    continue

                tr = Trace("voice")
                tr.mark("speech_end", last_voice)
                tr.mark("endpoint", now)
                audio = np.concatenate(buf[max(0, first_voiced - 3):]).astype(np.float32) / 32768.0
                self.post(state="… transcribing", color="#8fa8ff")
                try:
                    t = self.stt.transcribe(audio)
                except Exception as e:  # noqa: BLE001
                    tr.mark("stt_done")
                    self.post(reply=f"STT failed: {e}", ok=False)
                    state = "idle"
                    continue
                tr.mark("stt_done")
                tr.data.update({"stt_engine": t.engine, "audio_s": round(len(audio) / SR, 2), "avg_logprob": t.avg_logprob})
                if t.text.strip():
                    self.post(state="⚙ acting", color="#8fa8ff")
                    self.handle(t.text, tr)
                state, deadline, buf, first_voiced, last_voice = "followup", time.perf_counter() + FOLLOWUP_S, [], None, None
                vad.reset()
                self.post(state="● follow-up (8 s, no wake word needed)", color="#7fd49a")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", help="skip audio: route and run this one command")
    ap.add_argument("--dry-run", action="store_true", help="route and resolve, but don't act")
    ap.add_argument("--yes", action="store_true", help="--text mode: approve risky actions")
    ap.add_argument("--no-hud", action="store_true")
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--devices", action="store_true", help="list mics and output devices")
    ap.add_argument("--stt", choices=["local", "groq"], default="local")
    ap.add_argument("--mic", type=int, default=None, help="input device index (see --devices)")
    ap.add_argument("--threshold", type=float, default=0.5, help="wake-word score threshold")
    ap.add_argument("--silence-ms", type=int, default=500, help="endpointing silence")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):   # piped output on Windows defaults to cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")
    load_env()

    if a.devices:
        import sounddevice as sd
        from ..platform.windows import audio
        print("Mics (index: name):")
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and sd.query_hostapis(d["hostapi"])["name"] == "MME":
                print(f"  {i}: {d['name']}")
        print("Output devices (use a substring in config/aliases.yaml audio_devices):")
        for d in audio.outputs():
            print(f"  {d.FriendlyName}")
        return 0

    events: "queue.Queue[dict]" = queue.Queue()

    def attach_agent(asst):
        try:
            from ..agent import loop as agent_loop
            asst.agent = agent_loop.handle
        except ImportError as e:
            print(f"[agent] unavailable: {e}")

    if a.text:
        a.no_hud = True
        asst = Assistant(a, events)
        if not a.dry_run:
            attach_agent(asst)
        rec = asst.run_text(a.text)
        time.sleep(0.2)
        while asst.speaker.speaking.is_set():
            time.sleep(0.1)
        return 0 if rec["ok"] else 1

    asst = Assistant(a, events)
    attach_agent(asst)
    stop = threading.Event()
    worker = threading.Thread(target=asst.audio_loop, args=(stop,), name="audio", daemon=True)
    worker.start()
    try:
        if a.no_hud:
            while worker.is_alive():
                worker.join(0.5)
        else:
            from ..hud.hud import Hud
            Hud(events).run()
    except KeyboardInterrupt:
        pass
    stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
