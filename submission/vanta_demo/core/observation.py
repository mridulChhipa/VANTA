"""The one record every probe produces (SPEC "One observation record for every probe")."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Element:
    ref: str                      # short id the LLM sees, e.g. "e12"
    role: str
    name: str = ""
    value: str = ""
    states: list[str] = field(default_factory=list)    # focused, offscreen, disabled, checked, expanded...
    actions: list[str] = field(default_factory=list)   # invoke, set_value, toggle, select, expand, scroll, range
    bbox: tuple[int, int, int, int] | None = None      # physical px: x, y, w, h
    depth: int = 0
    native: Any = None            # UIA RuntimeId / CDP backendDOMNodeId; never serialized for the LLM


@dataclass
class Observation:
    channel: str
    variant: str
    scenario: str
    captured_at: str
    capture_ms: float             # warm median for this channel/scenario
    capture_ms_cold: float        # first capture
    capture_ms_p95: float
    serialize_ms: float
    tokens: int                   # o200k (gpt-oss family)
    raw_elements: int
    pruned_elements: int
    actionable_share: float
    target_recall: float | None
    targets_hit: list[str]
    targets_missed: list[str]
    llm_text: str
    redactions: list[dict] = field(default_factory=list)   # {kind, count}; never the secret itself
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def metrics(self) -> dict:
        d = asdict(self)
        d.pop("llm_text")
        return d
