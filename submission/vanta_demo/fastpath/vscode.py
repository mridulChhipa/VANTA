"""VS Code's recently used folders (O11 personal context), newest first.

Current VS Code no longer keeps `history.recentlyOpenedPathsList`; each opened folder has
workspaceStorage/<hash>/workspace.json, and its state.vscdb is rewritten while the folder is in use,
so its modification time orders folders by recency.
"""
from __future__ import annotations

import glob
import json
import os
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlparse

STORAGE = os.path.expandvars(r"%APPDATA%\Code\User\workspaceStorage")
CODE_EXE = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe")


@dataclass
class Workspace:
    name: str
    path: str
    used: float


def _uri_to_path(uri: str) -> str | None:
    u = urlparse(uri)
    if u.scheme != "file":
        return None                      # remote / WSL workspaces are out of scope tonight
    p = unquote(u.path)
    if re.match(r"^/[A-Za-z]:", p):
        p = p[1:]
    return os.path.normpath(p)


def recent() -> list[Workspace]:
    out: dict[str, Workspace] = {}
    for wj in glob.glob(os.path.join(STORAGE, "*", "workspace.json")):
        try:
            d = json.load(open(wj, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        path = _uri_to_path(d.get("folder") or d.get("workspace") or "")
        if not path or not os.path.exists(path):
            continue
        db = os.path.join(os.path.dirname(wj), "state.vscdb")
        used = os.path.getmtime(db if os.path.exists(db) else wj)
        name = os.path.splitext(os.path.basename(path.rstrip("\\/")))[0]
        if path not in out or out[path].used < used:
            out[path] = Workspace(name, path, used)
    return sorted(out.values(), key=lambda w: w.used, reverse=True)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find(query: str) -> list[Workspace]:
    """Most recent first; exact-name matches before substring matches. 'scraper' also matches 'scrapers'."""
    q = _norm(query).rstrip("s")
    ws = recent()
    exact = [w for w in ws if _norm(w.name).rstrip("s") == q]
    part = [w for w in ws if q and q in _norm(w.name) and w not in exact]
    return exact + part
