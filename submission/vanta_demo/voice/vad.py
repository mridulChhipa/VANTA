"""Streaming Silero VAD v6, using the ONNX file faster-whisper already ships (no torch)."""
from __future__ import annotations

import os

import faster_whisper
import numpy as np
import onnxruntime

FRAME = 512      # samples per VAD frame at 16 kHz (32 ms)
CONTEXT = 64


class StreamingVAD:
    def __init__(self):
        path = os.path.join(os.path.dirname(faster_whisper.__file__), "assets", "silero_vad_v6.onnx")
        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.log_severity_level = 4
        self.sess = onnxruntime.InferenceSession(path, providers=["CPUExecutionProvider"], sess_options=opts)
        self.reset()

    def reset(self) -> None:
        self.h = np.zeros((1, 1, 128), dtype=np.float32)
        self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.ctx = np.zeros((CONTEXT,), dtype=np.float32)
        self._pending = np.zeros((0,), dtype=np.float32)

    def frame_prob(self, frame: np.ndarray) -> float:
        """frame: float32 in [-1, 1], exactly FRAME samples."""
        x = np.concatenate([self.ctx, frame])[None, :].astype(np.float32)
        out, self.h, self.c = self.sess.run(None, {"input": x, "h": self.h, "c": self.c})
        self.ctx = frame[-CONTEXT:]
        return float(np.asarray(out).reshape(-1)[0])

    def feed(self, pcm16: np.ndarray) -> list[float]:
        """Any number of int16 samples in; one probability per complete 512-sample frame out."""
        self._pending = np.concatenate([self._pending, pcm16.astype(np.float32) / 32768.0])
        probs = []
        while len(self._pending) >= FRAME:
            probs.append(self.frame_prob(self._pending[:FRAME]))
            self._pending = self._pending[FRAME:]
        return probs
