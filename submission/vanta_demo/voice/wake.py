"""Wake word: openWakeWord's pre-trained "hey jarvis" (ONNX, CPU). Models are CC BY-NC-SA 4.0."""
from __future__ import annotations

import os
import sys
import types

import numpy as np

# openwakeword/__init__ imports its training helper, which needs scipy + scikit-learn.
# Inference never uses it, so stub that one module instead of installing ~150 MB.
_stub = types.ModuleType("openwakeword.custom_verifier_model")
_stub.train_custom_verifier = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("not installed"))
sys.modules.setdefault("openwakeword.custom_verifier_model", _stub)

import openwakeword  # noqa: E402
from openwakeword.model import Model  # noqa: E402
from openwakeword.utils import download_models  # noqa: E402

WAKE_MODEL = "hey_jarvis"
CHUNK = 1280            # 80 ms at 16 kHz: openWakeWord's frame size


class WakeWord:
    def __init__(self, threshold: float = 0.5):
        def present():  # the package lists model paths whether or not the files were downloaded
            return [p for p in openwakeword.get_pretrained_model_paths("onnx") if WAKE_MODEL in p and os.path.exists(p)]
        paths = present()
        if not paths:
            download_models([WAKE_MODEL])   # small files from openWakeWord's GitHub releases
            paths = present()
        self.model = Model(wakeword_models=paths, inference_framework="onnx")
        self.threshold = threshold

    def feed(self, pcm16: np.ndarray) -> float:
        """pcm16: int16 mono 16 kHz, ideally CHUNK samples. Returns the wake score (0..1)."""
        scores = self.model.predict(pcm16)
        return max(scores.values()) if scores else 0.0

    def reset(self) -> None:
        self.model.reset()
