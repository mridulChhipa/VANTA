"""Serializers: what exactly the LLM reads. Two shapes, compared in the report."""
from __future__ import annotations

from .observation import Element


def _clip(s: str, n: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def line(e: Element, name_cap: int = 80) -> str:
    parts = [e.ref, e.role]
    if e.name:
        parts.append(f'"{_clip(e.name, name_cap)}"')
    if e.value:
        parts.append(f"={_clip(e.value, 40)}")
    if e.actions:
        parts.append("[" + ",".join(e.actions) + "]")
    if e.states:
        parts.append("{" + ",".join(e.states) + "}")
    return " ".join(parts)


def outline(elements: list[Element], name_cap: int = 80) -> str:
    """Indented tree, one element per line."""
    return "\n".join("  " * e.depth + line(e, name_cap) for e in elements)


def compact(elements: list[Element], name_cap: int = 60) -> str:
    """Flat list, no hierarchy."""
    return "\n".join(line(e, name_cap) for e in elements)
