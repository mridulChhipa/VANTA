"""Comet on a SEPARATE agent profile, driven over the Chrome DevTools Protocol (raw websockets).

Your main Comet profile is never touched: it already uses port 9222, so the agent profile uses
CDP_PORT (default 9333) and its own --user-data-dir under data/.
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]       # submission/
PROFILE = ROOT / "data" / "agent-profile"


def port() -> int:
    return int(os.environ.get("CDP_PORT", "9333"))


def comet_exe() -> str:
    return os.path.expandvars(os.environ.get(
        "COMET_EXE", r"%LOCALAPPDATA%\Perplexity\Comet\Application\comet.exe"))


def http(path: str, timeout: float = 2.0):
    with urllib.request.urlopen(f"http://127.0.0.1:{port()}{path}", timeout=timeout) as r:
        return json.load(r)


def is_up() -> bool:
    try:
        http("/json/version", timeout=0.5)
        return True
    except OSError:
        return False


def new_tab(url: str) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{port()}/json/new?{url}", method="PUT")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


def launch(urls: list[str]) -> None:
    """Start the agent-profile Comet (if not already up), then open the given tabs over CDP.

    Comet ignores start URLs on a fresh profile and shows its onboarding page instead
    (even with --no-first-run), so tabs are always opened through /json/new.
    """
    started = not is_up()
    if started:
        PROFILE.mkdir(parents=True, exist_ok=True)
        subprocess.Popen([comet_exe(), f"--remote-debugging-port={port()}", f"--user-data-dir={PROFILE}",
                          "--no-first-run", "--no-default-browser-check"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        while time.time() < deadline and not is_up():
            time.sleep(0.25)
        if not is_up():
            raise RuntimeError(f"agent-profile Comet did not open CDP on port {port()}")
    open_now = {strip_query(t.get("url", "")) for t in pages()}
    for u in urls:
        if strip_query(u) not in open_now:
            new_tab(u)
    if not urls and not open_now:
        new_tab("about:blank")      # a real window first, so closing the onboarding one can't quit Comet
    close_onboarding(4.0 if started else 0.0)


def _agent_windows() -> list[tuple[int, str]]:
    """(hwnd, title) of visible top-level windows owned by THIS profile's Comet processes only."""
    import psutil
    import win32gui
    import win32process
    prof = str(PROFILE).lower()
    pids = {p.pid for p in psutil.process_iter(["name", "cmdline"])
            if (p.info["name"] or "").lower() == "comet.exe"
            and any(prof in (a or "").lower() for a in (p.info["cmdline"] or []))}
    out: list[tuple[int, str]] = []

    def cb(h, _):
        if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] in pids:
            out.append((h, win32gui.GetWindowText(h)))
        return True
    win32gui.EnumWindows(cb, None)
    return out


def close_onboarding(wait_s: float = 4.0) -> bool:
    """Close the agent profile's onboarding window (its own top-level window, titled just "Comet").

    Comet re-opens the onboarding page if only the target is closed, but closing its window
    (WM_CLOSE, same as clicking X) removes it and leaves the browser running. Measured 2026-12-07.
    """
    import win32con
    import win32gui
    deadline = time.time() + wait_s
    while not any("perplexity-onboarding" in t.get("url", "") for t in http("/json/list")):
        if time.time() >= deadline:
            return False
        time.sleep(0.25)
    closed = False
    for h, title in _agent_windows():
        if title == "Comet":
            win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
            closed = True
    return closed


def _internal(url: str) -> bool:
    # Comet exposes its own UI (onboarding, new tab, the Perplexity sidecar) as ordinary page targets.
    return url.startswith(("chrome://", "comet://", "devtools://")) or "perplexity.ai/sidecar" in url


def pages(include_internal: bool = False) -> list[dict]:
    return [t for t in http("/json/list")
            if t.get("type") == "page" and (include_internal or not _internal(t.get("url", "")))]


def strip_query(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


class Session:
    """Minimal synchronous CDP session on one page target."""

    def __init__(self, ws_url: str):
        self._ws = connect(ws_url, max_size=256 * 1024 * 1024, open_timeout=5)
        self._ids = itertools.count(1)

    def send(self, method: str, params: dict | None = None, timeout: float = 15.0) -> dict:
        mid = next(self._ids)
        self._ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while True:
            msg = json.loads(self._ws.recv(timeout=max(0.1, deadline - time.time())))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})

    def eval(self, expr: str):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return r.get("result", {}).get("value")

    def close(self) -> None:
        self._ws.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def session_for(url_contains: str) -> tuple[Session, dict]:
    for t in pages():
        if url_contains in t.get("url", ""):
            return Session(t["webSocketDebuggerUrl"]), t
    raise LookupError(f"no agent-profile tab whose URL contains {url_contains!r}")
