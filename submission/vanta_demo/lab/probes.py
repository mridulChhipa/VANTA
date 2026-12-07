"""Probes O1, O3, O5, O7. Each: capture() -> Raw, plus named variants (prune + serialize).

A variant returns (llm_text, kept_elements). The runner times capture and serialization,
redacts, counts tokens and scores targets.
"""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401  (DPI + MTA first)

import json
import re
import subprocess
import time
from dataclasses import dataclass, field
from typing import Callable

import psutil

from ..browser import cdp
from ..core import serialize
from ..core.observation import Element
from ..platform.windows import ocr, uia, windows


@dataclass
class Raw:
    elements: list[Element]
    header: str = ""                       # context line(s) every variant starts with
    extra: dict = field(default_factory=dict)  # sub-timings, debug data -> raw.json
    notes: list[str] = field(default_factory=list)


Variant = Callable[[Raw], tuple[str, list[Element]]]


class Probe:
    channel = ""
    label = ""
    variants: dict[str, Variant] = {}

    def applicable(self, scn: dict) -> str | None:
        """None if it applies, else the reason it doesn't."""
        return None

    def capture(self, scn: dict) -> Raw:
        raise NotImplementedError


def _timed(extra: dict, key: str, fn):
    t = time.perf_counter()
    try:
        return fn()
    finally:
        extra.setdefault("sub_ms", {})[key] = round((time.perf_counter() - t) * 1000, 1)


def _window(scn: dict) -> windows.Window:
    w = windows.find_window(scn["window"]["process"], scn["window"].get("title"))
    if not w:
        raise LookupError(f"no window for {scn['window']}; run setup first")
    if w.minimized:
        raise LookupError("window is minimized; restore it")
    return w


# --------------------------------------------------------------------------- O1 system state

_PS_SYS = r"""
$o = @{}
try { $o.brightness = (Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness } catch { $o.brightness = $null }
try { $o.bluetooth = @(Get-PnpDevice -Class Bluetooth -PresentOnly -ErrorAction Stop | Where-Object { $_.FriendlyName -notmatch 'Enumerator|Adapter|Microsoft|Intel|Realtek|MediaTek|Qualcomm|Generic|Transport|RFCOMM|LE ' } | ForEach-Object { @{ name = $_.FriendlyName; status = "$($_.Status)" } }) } catch { $o.bluetooth = @() }
$o | ConvertTo-Json -Compress -Depth 4
"""


def _netsh(*args: str) -> str:
    return subprocess.run(["netsh", "wlan", *args], capture_output=True, text=True, timeout=10).stdout


def _parse_kv(block: str) -> dict:
    out = {}
    for line in block.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


class O1System(Probe):
    channel = "O1"
    label = "System state APIs"

    def capture(self, scn: dict) -> Raw:
        import warnings
        warnings.filterwarnings("ignore", module="pycaw")  # inactive devices raise harmless property errors
        from pycaw.utils import AudioUtilities  # imported lazily: COM after com.py
        ex: dict = {}
        state: dict = {}

        def audio():
            default_id = AudioUtilities.GetSpeakers().id
            outs, ins = [], []
            for d in AudioUtilities.GetAllDevices():
                if "Active" not in str(d.state):
                    continue
                is_render = d.id.startswith("{0.0.0.")
                item = {"name": d.FriendlyName}
                if is_render:
                    try:
                        item["volume"] = round(d.EndpointVolume.GetMasterVolumeLevelScalar() * 100)
                        item["muted"] = bool(d.EndpointVolume.GetMute())
                    except Exception:  # noqa: BLE001
                        pass
                    item["default"] = d.id == default_id
                    outs.append(item)
                else:
                    ins.append(item)
            return {"outputs": outs, "inputs": ins}

        state["audio"] = _timed(ex, "audio", audio)

        def wifi():
            cur = _parse_kv(_netsh("show", "interfaces"))
            nets_txt = _netsh("show", "networks")
            nets = re.findall(r"^SSID \d+ : (.*)$", nets_txt, re.M)
            return {"connected": cur.get("ssid") if cur.get("state", "").startswith("connected") else None,
                    "signal": cur.get("signal"),
                    "visible": [n.strip() for n in nets if n.strip()],
                    "scan_note": None if nets else "no networks listed (Location permission off?)"}

        state["wifi"] = _timed(ex, "wifi_netsh", wifi)

        def battery():
            b = psutil.sensors_battery()
            return None if b is None else {"percent": round(b.percent), "plugged": b.power_plugged}

        state["battery"] = _timed(ex, "battery", battery)

        def ps():
            out = subprocess.run(["powershell", "-NoProfile", "-Command", _PS_SYS],
                                 capture_output=True, text=True, timeout=20).stdout
            return json.loads(out or "{}")

        more = _timed(ex, "brightness_bluetooth_powershell", ps)
        state["brightness"] = more.get("brightness")
        bt = more.get("bluetooth") or []
        state["bluetooth"] = bt if isinstance(bt, list) else [bt]

        els: list[Element] = []

        def add(role, name, value="", actions=(), states=()):
            els.append(Element(ref=f"e{len(els) + 1}", role=role, name=name, value=str(value),
                               actions=list(actions), states=list(states)))

        for o in state["audio"]["outputs"]:
            add("audio_output", o["name"], f"{o.get('volume', '?')}%",
                ["set_volume", "mute"], (["default"] if o.get("default") else []) + (["muted"] if o.get("muted") else []))
        for i in state["audio"]["inputs"]:
            add("audio_input", i["name"], "", ["set_default"])
        w = state["wifi"]
        for n in w["visible"]:
            add("wifi_network", n, "", ["connect"], ["connected"] if n == w["connected"] else [])
        if w["connected"] and w["connected"] not in w["visible"]:
            add("wifi_network", w["connected"], w.get("signal") or "", ["disconnect"], ["connected"])
        for d in state["bluetooth"]:
            add("bluetooth_device", d.get("name", "?"), d.get("status", ""), ["connect"])
        if state["brightness"] is not None:
            add("brightness", "Display brightness", f"{state['brightness']}%", ["set_value"])
        if state["battery"]:
            add("battery", "Battery", f"{state['battery']['percent']}%", [],
                ["plugged_in"] if state["battery"]["plugged"] else [])
        ex["state"] = state
        return Raw(els, header="# System state", extra=ex)

    def _json(raw: Raw):
        s = raw.extra["state"]
        return json.dumps(s, separators=(",", ":"), ensure_ascii=False), raw.elements

    def _compact(raw: Raw):
        return raw.header + "\n" + serialize.compact(raw.elements), raw.elements

    variants = {"json": _json, "compact-ids": _compact}


# --------------------------------------------------------------------------- O3 UIA tree

def _prune_uia(els: list[Element]) -> list[Element]:
    """Drop offscreen; drop unnamed, non-interactive structure; re-depth to kept ancestors."""
    kept: list[Element] = []
    stack: list[tuple[int, int]] = []      # (orig depth, new depth) of kept ancestors
    for e in els:
        while stack and stack[-1][0] >= e.depth:
            stack.pop()
        interactive = bool(e.actions)
        named = bool(e.name.strip()) or bool(e.value.strip())
        keep = "offscreen" not in e.states and (interactive or named)
        if keep:
            new_depth = stack[-1][1] + 1 if stack else 0
            ke = Element(**{**e.__dict__, "depth": new_depth})
            kept.append(ke)
            stack.append((e.depth, new_depth))
    return kept


def _interactive(els: list[Element]) -> list[Element]:
    return [Element(**{**e.__dict__, "depth": 0}) for e in els
            if e.actions and "offscreen" not in e.states and "disabled" not in e.states]


class O3Uia(Probe):
    channel = "O3"
    label = "UI Automation tree (scenario window)"

    def capture(self, scn: dict) -> Raw:
        w = _window(scn)
        els = uia.tree(w.hwnd)
        return Raw(els, header=f'# Window: "{w.title}" ({w.process})', extra={"window_rect": w.rect})

    variants = {
        "full-outline": lambda r: (r.header + "\n" + serialize.outline(r.elements), r.elements),
        "pruned-outline": lambda r: (lambda k: (r.header + "\n" + serialize.outline(k), k))(_prune_uia(r.elements)),
        "interactive-compact": lambda r: (lambda k: (r.header + "\n" + serialize.compact(k), k))(_interactive(r.elements)),
    }


# --------------------------------------------------------------------------- O5 CDP (agent profile)

_CLICK = {"button", "link", "menuitem", "menuitemcheckbox", "menuitemradio", "tab", "checkbox", "switch",
          "radio", "option", "treeitem", "togglebutton", "popupbutton"}
_TYPE = {"textbox", "searchbox", "combobox", "textfield"}
_RANGE = {"slider", "spinbutton", "scrollbar"}
_NOISE = {"generic", "none", "InlineTextBox", "LineBreak", "presentation"}

_MEDIA_JS = r"""(() => {
  const v = document.querySelector('video'); if (!v) return null;
  const p = document.querySelector('#movie_player');
  return {paused: v.paused, muted: v.muted,
          volume: (p && p.getVolume) ? p.getVolume() : Math.round(v.volume * 100),
          time: Math.round(v.currentTime), duration: Math.round(v.duration || 0)};
})()"""


def _ax_to_elements(nodes: list[dict]) -> list[Element]:
    by_id = {n["nodeId"]: n for n in nodes}
    root = next((n for n in nodes if not n.get("parentId")), nodes[0] if nodes else None)
    out: list[Element] = []

    def val(n, key):
        return ((n.get(key) or {}).get("value")) or ""

    def walk(n, depth):
        if n.get("ignored"):
            for c in n.get("childIds", []):
                if c in by_id:
                    walk(by_id[c], depth)
            return
        role = val(n, "role")
        props = {p["name"]: (p.get("value") or {}).get("value") for p in n.get("properties", [])}
        states = [s for s in ("focused", "disabled", "expanded", "selected") if props.get(s)]
        if props.get("checked") in (True, "true"):
            states.append("checked")
        if props.get("expanded") is False:
            states.append("collapsed")
        actions = (["click"] if role in _CLICK else []) + (["type"] if role in _TYPE else []) + \
                  (["set_value"] if role in _RANGE else [])
        value = str(props.get("valuetext") or val(n, "value") or "")
        out.append(Element(ref=f"e{len(out) + 1}", role=role, name=str(val(n, "name")), value=value,
                           states=states, actions=actions, depth=depth, native=n.get("backendDOMNodeId")))
        for c in n.get("childIds", []):
            if c in by_id:
                walk(by_id[c], depth + 1)

    if root:
        walk(root, 0)
    return out


def _prune_ax(els: list[Element]) -> list[Element]:
    kept: list[Element] = []
    stack: list[tuple[int, int, str]] = []    # orig depth, new depth, name
    for e in els:
        while stack and stack[-1][0] >= e.depth:
            stack.pop()
        parent_name = stack[-1][2] if stack else ""
        noise = e.role in _NOISE and not e.name
        dup_text = e.role == "StaticText" and parent_name and e.name.strip() in parent_name
        if noise or dup_text or (e.role == "StaticText" and not e.name.strip()):
            continue
        nd = stack[-1][1] + 1 if stack else 0
        kept.append(Element(**{**e.__dict__, "depth": nd}))
        stack.append((e.depth, nd, e.name))
    return kept


class O5Cdp(Probe):
    channel = "O5"
    label = "DevTools Protocol (agent profile)"

    def applicable(self, scn: dict) -> str | None:
        if not scn.get("cdp_url"):
            return "not a browser scenario"
        if not cdp.is_up():
            return f"agent-profile Comet not running on port {cdp.port()} (run lab setup)"
        return None

    def capture(self, scn: dict) -> Raw:
        ex: dict = {}
        tabs = _timed(ex, "tab_list", cdp.pages)
        sess, tgt = cdp.session_for(scn["cdp_url"])
        with sess:
            nodes = _timed(ex, "ax_tree", lambda: sess.send("Accessibility.getFullAXTree").get("nodes", []))
            media = _timed(ex, "media_js", lambda: sess.eval(_MEDIA_JS))
        els = _ax_to_elements(nodes)
        tab_lines = [f'tab{i + 1} "{t["title"]}" {cdp.strip_query(t["url"])}'
                     + (" {active}" if t["id"] == tgt["id"] else "") for i, t in enumerate(tabs)]
        media_line = ""
        if media:
            state = "paused" if media["paused"] else "playing"
            media_line = (f'media video {state} volume={media["volume"]}%{" muted" if media["muted"] else ""} '
                          f't={media["time"]}s/{media["duration"]}s [play,pause,set_volume,seek]')
            els.insert(0, Element(ref="m1", role="media", name="video", actions=["play", "pause", "set_volume", "seek"],
                                  value=f'{state} volume {media["volume"]}%'))
        header = "# Tabs\n" + "\n".join(tab_lines) + ("\n# Media\n" + media_line if media_line else "") + \
                 f'\n# Page: "{tgt["title"]}"'
        ex["raw_ax_nodes"] = len(nodes)
        return Raw(els, header=header, extra=ex)

    variants = {
        "ax-full-outline": lambda r: (r.header + "\n" + serialize.outline([e for e in r.elements if e.role != "media"]), r.elements),
        "ax-pruned-outline": lambda r: (lambda k: (r.header + "\n" + serialize.outline(k), k))(_prune_ax(r.elements)),
        "interactive-compact": lambda r: (lambda k: (r.header + "\n" + serialize.compact(k), k))(
            [Element(**{**e.__dict__, "depth": 0}) for e in r.elements if e.actions and e.role != "media"]),
    }


# --------------------------------------------------------------------------- O7 OCR

class O7Ocr(Probe):
    channel = "O7"
    label = "Windows OCR of the window"

    def capture(self, scn: dict) -> Raw:
        ex: dict = {}
        w = _window(scn)
        px, W, H = _timed(ex, "screen_capture", lambda: windows.capture_window(w.hwnd))
        if max(W, H) > ocr.max_dim():
            raise RuntimeError(f"window {W}x{H} exceeds OCR max {ocr.max_dim()}")
        lines = _timed(ex, "ocr", lambda: ocr.recognize(px, W, H))
        els = [Element(ref=f"t{i + 1}", role="text", name=l.text, bbox=l.bbox) for i, l in enumerate(lines)]
        return Raw(els, header=f'# OCR of window "{w.title}" ({W}x{H} px)', extra=ex,
                   notes=["OCR gives text and boxes only: no roles, states or actions; clicking means coordinates (A6)."])

    def _lines(raw: Raw):
        return raw.header + "\n" + "\n".join(e.name for e in raw.elements), raw.elements

    def _boxes(raw: Raw):
        def b(e):
            x, y, w, h = e.bbox
            return f"{e.ref} @{x // 10 * 10},{y // 10 * 10} {e.name}"
        return raw.header + "\n" + "\n".join(b(e) for e in raw.elements), raw.elements

    variants = {"lines": _lines, "lines-with-boxes": _boxes}


PROBES: dict[str, Probe] = {p.channel: p for p in (O1System(), O3Uia(), O5Cdp(), O7Ocr())}
