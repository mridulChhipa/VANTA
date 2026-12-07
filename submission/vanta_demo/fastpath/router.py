"""Rule-based router: transcript -> (intent, slots) in well under 50 ms, or None for the agent path.

Handles Indian-English phrasing and a little Hinglish ("courses wala folder kholo",
"speaker ka volume 3 percent kar do").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40,
        "fifty": 50, "sixty": 60, "seventy": 70, "seventy five": 75, "eighty": 80, "ninety": 90,
        "hundred": 100, "a hundred": 100, "one hundred": 100, "full": 100, "max": 100}


@dataclass
class Route:
    intent: str                       # open_folder | set_volume | open_vscode | focus_window | dictate | agent
    slots: dict = field(default_factory=dict)
    rule: str = ""


def normalise(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^(hey\s+)?jarvis[,.!]?\s*", "", t, flags=re.I)          # wake word echoed in transcript
    return t


def _number(s: str) -> int | None:
    m = re.search(r"(\d{1,3})", s)
    if m:
        return int(m.group(1))
    s = s.lower()
    for k in sorted(_NUM, key=len, reverse=True):
        if re.search(rf"\b{k}\b", s):
            return _NUM[k]
    return None


def route(text: str, aliases: dict) -> Route:
    raw = normalise(text)
    t = raw.lower().strip(" .!?")

    # D6 dictation first: everything after the target is text, never a command.
    m = re.match(r"^(?:please\s+)?(?:type|write|likho)\s+(?:this|that|the following)?\s*(?:into|onto|in|on|to)?\s*(.*)$",
                 raw.strip(), flags=re.I | re.S)
    if m:
        rest = m.group(1).strip()
        targets = aliases.get("dictate_targets", {})
        for name in sorted(targets, key=len, reverse=True):
            mm = re.match(rf"^{re.escape(name)}\s*[:,.\-–]?\s*(.+)$", rest, flags=re.I | re.S)
            if mm:
                return Route("dictate", {"target": name, "text": mm.group(1).strip()}, "type-into-target")
        mm = re.match(r"^(?:here|this window)?\s*[:,\-–]\s*(.+)$", rest, flags=re.S)
        if mm:
            return Route("dictate", {"target": None, "text": mm.group(1).strip()}, "type-here")

    # D2 device volume (OS mixer), e.g. "set speaker volume to 3%", "speaker ka volume 3 percent kar do"
    devs = aliases.get("audio_devices", {})
    dev_rx = "|".join(sorted((re.escape(d) for d in devs), key=len, reverse=True)) or "speaker"
    m = re.search(rf"\b({dev_rx})s?\b.*?\bvolume\b(.*)$|\bvolume\b.*?\b(?:of|for|on)\s+(?:the\s+)?({dev_rx})s?\b(.*)$", t)
    if m and "youtube" not in t and "video" not in t:
        dev = (m.group(1) or m.group(3)).lower()
        n = _number(m.group(2) or m.group(4) or "")
        if n is not None:
            return Route("set_volume", {"device": dev, "percent": n}, "device-volume")

    # D3 VS Code project
    m = re.search(r"\b(?:open|launch|start|khol\w*)\b.*?\b(?:vs\s?code|vscode|visual studio code|code)\b.*?"
                  r"\b(?:with|for|on)?\s*(?:the|my)?\s*([\w\-]+)\s+(?:project|repo|folder|workspace)\b", t)
    if not m:
        m = re.search(r"\b([\w\-]+)\s+(?:project|repo)\b.*\b(?:in|on)\s+(?:vs\s?code|vscode|code)\b", t)
    if m:
        return Route("open_vscode", {"project": m.group(1)}, "vscode-project")

    # D1 folder by alias: "open my courses folder", "courses wala folder kholo"
    folders = aliases.get("folders", {})
    m = re.search(r"\b(?:open|show|go to|khol\w*)\b.*?\b(?:my\s+|the\s+)?([\w\-]+)\s+(?:wala\s+|vala\s+)?(?:folder|directory)\b", t) \
        or re.search(r"\b([\w\-]+)\s+(?:wala\s+|vala\s+)?(?:folder|directory)\s+(?:kholo|khol do|open)\b", t)
    if m:
        alias = m.group(1).rstrip("s") if m.group(1).rstrip("s") in folders else m.group(1)
        return Route("open_folder", {"alias": alias}, "folder-alias")

    # Focus a window: "switch to VS Code", "go to Comet"
    m = re.match(r"^(?:switch|go|jump|change)\s+(?:back\s+)?to\s+(.+)$|^(?:focus|show)\s+(.+?)(?:\s+window)?$", t)
    if m:
        return Route("focus_window", {"app": (m.group(1) or m.group(2)).strip()}, "focus")

    return Route("agent", {"text": raw}, "no-rule")
