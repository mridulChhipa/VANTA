"""Speech to text: faster-whisper large-v3-turbo on the GPU, with Groq's hosted Whisper as the fallback."""
from __future__ import annotations

import io
import json
import os
import time
import urllib.request
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "data" / "models" / "faster-whisper-large-v3-turbo"

# Biases decoding toward names you actually say (aliases, apps). Kept short: long prompts slow decoding.
PROMPT = "Open my courses folder. Set speaker volume to 3%. Open VS Code with the scrapers project. " \
         "Type this into Claude Code. Play lofi music on YouTube in Comet."


@dataclass
class Transcript:
    text: str
    engine: str
    ms: float
    language: str = "en"
    avg_logprob: float | None = None


class LocalWhisper:
    def __init__(self, device: str = "cuda", compute_type: str = "int8_float16"):
        from faster_whisper import WhisperModel
        t = time.perf_counter()
        self.model = WhisperModel(str(MODEL_DIR), device=device, compute_type=compute_type)
        self.load_ms = (time.perf_counter() - t) * 1000
        self.transcribe(np.zeros(16000, dtype=np.float32))   # warm-up: first CUDA call is slow

    def transcribe(self, audio: np.ndarray, language: str | None = "en") -> Transcript:
        t = time.perf_counter()
        segs, info = self.model.transcribe(audio, language=language, beam_size=1, without_timestamps=True,
                                           condition_on_previous_text=False, initial_prompt=PROMPT,
                                           vad_filter=False)
        segs = list(segs)
        text = " ".join(s.text.strip() for s in segs).strip()
        lp = float(np.mean([s.avg_logprob for s in segs])) if segs else None
        return Transcript(text, "faster-whisper large-v3-turbo (GPU)", (time.perf_counter() - t) * 1000,
                          info.language, lp)


class GroqWhisper:
    """Fallback if CUDA misbehaves. Sends the utterance audio to Groq (no screen data)."""

    def __init__(self, api_key: str | None = None, model: str = "whisper-large-v3-turbo"):
        self.key = api_key or os.environ.get("GROQ_API_KEY")
        if not self.key:
            raise RuntimeError("GROQ_API_KEY not set")
        self.model = model

    def transcribe(self, audio: np.ndarray, language: str | None = "en") -> Transcript:
        t = time.perf_counter()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        boundary = uuid.uuid4().hex
        fields = {"model": self.model, "prompt": PROMPT, "response_format": "json"}
        if language:
            fields["language"] = language
        body = b"".join(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                        for k, v in fields.items())
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"u.wav\"\r\n"
                 f"Content-Type: audio/wav\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", data=body,
                                     headers={"Authorization": f"Bearer {self.key}",
                                              "Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            text = json.load(r).get("text", "").strip()
        return Transcript(text, f"groq {self.model}", (time.perf_counter() - t) * 1000)


def load(prefer: str = "local"):
    if prefer == "local":
        try:
            return LocalWhisper()
        except Exception as e:  # noqa: BLE001
            print(f"[stt] local Whisper failed ({type(e).__name__}: {e}); falling back to Groq")
    return GroqWhisper()
