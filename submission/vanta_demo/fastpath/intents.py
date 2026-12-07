"""Fast-path executors: intent + slots -> direct OS call -> cheap verification. No LLM."""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401

import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..platform.windows import audio, input as winput, windows
from . import vscode
from .router import Route

ROOT = Path(__file__).resolve().parents[2]


def load_aliases() -> dict:
    return yaml.safe_load((ROOT / "config" / "aliases.yaml").read_text(encoding="utf-8")) or {}


@dataclass
class Result:
    ok: bool
    say: str
    detail: dict = field(default_factory=dict)


def find_app_window(app: str, aliases: dict) -> windows.Window | None:
    spec = aliases.get("windows", {}).get(app.lower().strip())
    wins = windows.list_windows()
    if spec:
        for w in wins:
            if (not spec.get("title") or re.search(spec["title"], w.title)) and \
               (not spec.get("process") or re.search(spec["process"], w.process)):
                return w
    q = re.sub(r"[^a-z0-9 ]", "", app.lower())
    for w in wins:  # fallback: spoken name inside the title or process name
        hay = (w.title + " " + w.process).lower()
        if q and all(tok in hay for tok in q.split()):
            return w
    return None


def run(r: Route, aliases: dict, dry_run: bool = False) -> Result:
    s = r.slots
    if r.intent == "open_folder":
        path = aliases.get("folders", {}).get(s["alias"])
        if not path:
            return Result(False, f"I don't know a folder called {s['alias']} yet.", {"alias": s["alias"]})
        path = os.path.expanduser(path)
        if not os.path.isdir(path):
            return Result(False, f"The {s['alias']} folder doesn't exist at {path}.")
        if not dry_run:
            os.startfile(path)
        return Result(True, f"Opening {s['alias']}.", {"path": path})

    if r.intent == "set_volume":
        name = aliases.get("audio_devices", {}).get(s["device"], s["device"])
        dev = audio.find_output(name)
        if dev is None:
            return Result(False, f"No active {s['device']} output is connected.", {"looked_for": name})
        got = s["percent"] if dry_run else audio.set_volume(dev, s["percent"])
        ok = got == s["percent"]
        return Result(ok, f"{s['device'].capitalize()} volume is {got} percent.",
                      {"device": dev.FriendlyName, "requested": s["percent"], "read_back": got})

    if r.intent == "open_vscode":
        matches = vscode.find(s["project"])
        if not matches:
            return Result(False, f"I couldn't find a recent VS Code project called {s['project']}.")
        top = matches[0]
        if not dry_run:
            subprocess.Popen([vscode.CODE_EXE, top.path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        extra = f" There are {len(matches) - 1} other matches." if len(matches) > 1 else ""
        return Result(True, f"Opening {top.name} in VS Code.{extra}",
                      {"path": top.path, "others": [m.name for m in matches[1:4]]})

    if r.intent == "focus_window":
        w = find_app_window(s["app"], aliases)
        if not w:
            return Result(False, f"I can't see a {s['app']} window.")
        ok = True if dry_run else winput.focus(w.hwnd)
        return Result(ok, f"Switched to {s['app']}." if ok else f"Windows wouldn't let me focus {s['app']}.",
                      {"process": w.process})

    if r.intent == "dictate":
        text = re.sub(r"\.$", "", s["text"].strip())     # Whisper adds a closing period you didn't say
        if s.get("target"):
            app = aliases.get("dictate_targets", {}).get(s["target"], s["target"])
            w = find_app_window(app, aliases)
            if w is None and f"{app} (vs code)" in aliases.get("windows", {}):
                w = find_app_window(f"{app} (vs code)", aliases)   # e.g. Claude Code's panel inside VS Code
            if not w:
                return Result(False, f"I can't see a {s['target']} window to type into.")
            if not dry_run and not winput.focus(w.hwnd):
                return Result(False, f"Windows wouldn't let me focus {s['target']}.")
            if not dry_run:
                time.sleep(0.12)                        # let focus settle before keystrokes
        if not dry_run:
            winput.type_text(text)
        return Result(True, "Typed it. I didn't press enter.", {"chars": len(text), "target": s.get("target")})

    return Result(False, "That needs the agent path.", {"text": s.get("text")})
