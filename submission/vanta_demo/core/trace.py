"""Per-stage timestamps for every command, appended to data/traces/<date>.jsonl."""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Trace:
    def __init__(self, kind: str = "command"):
        self.id = uuid.uuid4().hex[:8]
        self.kind = kind
        self.t0 = time.perf_counter()
        self.marks: dict[str, float] = {}
        self.data: dict = {}

    def mark(self, name: str, at: float | None = None) -> float:
        """Record a stage time (perf_counter seconds; defaults to now). Returns it."""
        at = time.perf_counter() if at is None else at
        self.marks[name] = at
        return at

    def ms(self, a: str, b: str) -> float | None:
        if a in self.marks and b in self.marks:
            return round((self.marks[b] - self.marks[a]) * 1000, 1)
        return None

    def stages(self) -> dict[str, float | None]:
        return {
            "endpoint_wait": self.ms("speech_end", "endpoint"),
            "stt": self.ms("endpoint", "stt_done"),
            "route": self.ms("stt_done", "route_done"),
            "action": self.ms("route_done", "action_done"),
            "speech_end_to_action": self.ms("speech_end", "action_done"),
        }

    def save(self) -> dict:
        rec = {"id": self.id, "kind": self.kind, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "stages_ms": self.stages(), **self.data}
        d = ROOT / "data" / "traces"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{time.strftime('%Y%m%d')}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec
