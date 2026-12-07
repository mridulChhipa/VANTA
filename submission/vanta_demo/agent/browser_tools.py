"""Browser tools over CDP on the SEPARATE agent-profile Comet (A4).

The observation is the Perception Lab's measured winner for web pages: O5 interactive-only
(about 1.3K tokens, 100% target recall on YouTube), plus the tab list and media state.
Clicks are real CDP mouse events, so pages treat them as user gestures (autoplay with sound works).
"""
from __future__ import annotations

import json
import time

from ..browser import cdp
from ..core import redact
from ..lab.probes import _MEDIA_JS, _ax_to_elements

MAX_ELEMENTS = 120
NAME_CAP = 70

_state = {"target": None, "refs": {}}   # current tab id; ref -> backendDOMNodeId from the last snapshot


def _target() -> dict:
    ensure_browser()
    tabs = cdp.pages()
    if not tabs:                       # e.g. the user closed every tab: open one instead of failing
        t = cdp.new_tab("about:blank")
        _state["target"] = t["id"]
        tabs = cdp.pages(include_internal=True)
    for t in tabs:
        if t["id"] == _state["target"]:
            return t
    t = next((t for t in tabs if "youtube.com" in t["url"]), tabs[0])
    _state["target"] = t["id"]
    return t


def _session(t: dict | None = None) -> cdp.Session:
    t = t or _target()
    return cdp.Session(t["webSocketDebuggerUrl"])


def _wait_loaded(s: cdp.Session, timeout: float = 8.0, settle: float = 0.5) -> None:
    """Until the DOM is usable (readyState interactive/complete), plus a short settle for late content."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if s.eval("document.readyState") in ("interactive", "complete"):
                time.sleep(settle)
                return
        except RuntimeError:
            pass
        time.sleep(0.15)


def ensure_browser() -> str:
    if not cdp.is_up():
        cdp.launch([])
    return f"agent browser on port {cdp.port()}"


# --------------------------------------------------------------------------- tools

def browser_snapshot() -> str:
    ensure_browser()
    t = _target()
    with _session(t) as s:
        nodes = s.send("Accessibility.getFullAXTree").get("nodes", [])
        media = s.eval(_MEDIA_JS)
    els = [e for e in _ax_to_elements(nodes) if e.actions][:MAX_ELEMENTS]
    _state["refs"] = {e.ref: e.native for e in els}
    lines = ["# Tabs"] + [f'tab{i + 1} "{x["title"][:60]}" {cdp.strip_query(x["url"])}' + (" {current}" if x["id"] == t["id"] else "")
                          for i, x in enumerate(cdp.pages())]
    if media:
        lines += ["# Media", f'video {"paused" if media["paused"] else "playing"} volume={media["volume"]}%'
                             f'{" muted" if media["muted"] else ""} t={media["time"]}s/{media["duration"]}s']
    lines.append(f'# Page "{t["title"][:80]}" — interactive elements')
    for e in els:
        name = " ".join(e.name.split())[:NAME_CAP]
        lines.append(f'{e.ref} {e.role} "{name}"' + (f" ={e.value[:30]}" if e.value else "")
                     + (" {" + ",".join(e.states) + "}" if e.states else ""))
    return redact.redact_text("\n".join(lines))


def browser_navigate(url: str, new_tab: bool = False) -> str:
    ensure_browser()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    if new_tab:
        t = cdp.new_tab(url)
        _state["target"] = t["id"]
    t = _target()
    with _session(t) as s:
        s.send("Page.bringToFront")
        if not new_tab:
            s.send("Page.navigate", {"url": url})
        time.sleep(0.3)
        _wait_loaded(s)
        title = s.eval("document.title")
    _state["refs"] = {}
    # Return the snapshot right away: saves the model one round trip (~0.8 s and a re-send of context).
    return f'opened "{title}" {cdp.strip_query(url)}\n' + browser_snapshot()


def _node(ref: str) -> int:
    nid = _state["refs"].get(ref)
    if nid is None:
        raise KeyError(f"{ref} is not in the latest snapshot; call browser_snapshot first")
    return nid


def browser_click(ref: str) -> str:
    nid = _node(ref)
    with _session() as s:
        s.send("Page.bringToFront")
        before = s.eval("location.href")
        try:
            s.send("DOM.scrollIntoViewIfNeeded", {"backendNodeId": nid})
            quad = s.send("DOM.getBoxModel", {"backendNodeId": nid})["model"]["content"]
            x, y = sum(quad[0::2]) / 4, sum(quad[1::2]) / 4
            for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                s.send("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1})
            how = "mouse"
        except RuntimeError:
            obj = s.send("DOM.resolveNode", {"backendNodeId": nid})["object"]["objectId"]
            s.send("Runtime.callFunctionOn", {"objectId": obj, "functionDeclaration": "function(){this.click()}"})
            how = "js"
        time.sleep(0.8)
        _wait_loaded(s, 5)
        after, title = s.eval("location.href"), s.eval("document.title")
    return f'clicked {ref} ({how}). Now on "{title}" {cdp.strip_query(after)}' + \
           (" (page changed)" if after != before else "")


def browser_type(ref: str, text: str, submit: bool = False) -> str:
    nid = _node(ref)
    with _session() as s:
        s.send("DOM.focus", {"backendNodeId": nid})
        s.eval("document.activeElement && document.activeElement.select && document.activeElement.select()")
        s.send("Input.insertText", {"text": text})
        if submit:
            for kind in ("keyDown", "keyUp"):
                s.send("Input.dispatchKeyEvent", {"type": kind, "key": "Enter", "code": "Enter",
                                                  "windowsVirtualKeyCode": 13, "text": "\r" if kind == "keyDown" else ""})
            time.sleep(0.6)
            _wait_loaded(s, 6)
        title = s.eval("document.title")
    return f'typed {len(text)} chars into {ref}{" and pressed Enter" if submit else ""}. Page: "{title}"'


_MEDIA_ACT = r"""(async (action, value) => {
  const v = document.querySelector('video'); if (!v) return {error: 'no video on this page'};
  const p = document.querySelector('#movie_player');
  if (action === 'set_volume') {
    const n = Math.max(0, Math.min(100, Math.round(value)));
    if (p && p.setVolume) { p.unMute && p.unMute(); p.setVolume(n); } else { v.muted = false; v.volume = n / 100; }
  } else if (action === 'play') { p && p.playVideo ? p.playVideo() : await v.play(); }
  else if (action === 'pause') { p && p.pauseVideo ? p.pauseVideo() : v.pause(); }
  else if (action === 'mute') { p && p.mute ? p.mute() : (v.muted = true); }
  else if (action === 'unmute') { p && p.unMute ? p.unMute() : (v.muted = false); }
  else if (action === 'seek') { p && p.seekTo ? p.seekTo(value, true) : (v.currentTime = value); }
  await new Promise(r => setTimeout(r, 300));
  return {paused: v.paused, muted: p && p.isMuted ? p.isMuted() : v.muted,
          volume: p && p.getVolume ? p.getVolume() : Math.round(v.volume * 100), time: Math.round(v.currentTime),
          title: document.title};
})"""


def browser_media(action: str, value: float | None = None) -> str:
    """Acts on the page's own player (not the Windows mixer). Prefers the tab where a video is playing."""
    ensure_browser()
    tabs = cdp.pages()
    order = sorted(tabs, key=lambda t: ("youtube.com/watch" not in t["url"], t["id"] != _state["target"]))
    for t in order:
        with _session(t) as s:
            res = s.eval(f"({_MEDIA_ACT})({json.dumps(action)}, {json.dumps(value)})")
        if res and not res.get("error"):
            _state["target"] = t["id"]
            return "done; player now " + json.dumps(res)
    return "no tab with a video player"


def browser_tabs() -> str:
    ensure_browser()
    return "\n".join(f'tab{i + 1} "{t["title"][:70]}" {cdp.strip_query(t["url"])}' for i, t in enumerate(cdp.pages()))
