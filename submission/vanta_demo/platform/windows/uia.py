"""UI Automation tree of one window, fetched in ONE cross-process call with a CacheRequest.

Raw comtypes rather than a wrapper library: the cached subtree is the fast path, and the
wrappers walk element by element (one cross-process round-trip per property).
"""
from __future__ import annotations

from . import com  # noqa: F401  (DPI + MTA before comtypes)

import comtypes.client

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402

from ...core.observation import Element  # noqa: E402

_ROLE = {
    getattr(U, n): n[len("UIA_"):-len("ControlTypeId")].lower()
    for n in dir(U) if n.startswith("UIA_") and n.endswith("ControlTypeId")
}

P = {
    "name": U.UIA_NamePropertyId,
    "type": U.UIA_ControlTypePropertyId,
    "rect": U.UIA_BoundingRectanglePropertyId,
    "enabled": U.UIA_IsEnabledPropertyId,
    "focus": U.UIA_HasKeyboardFocusPropertyId,
    "offscreen": U.UIA_IsOffscreenPropertyId,
    "password": U.UIA_IsPasswordPropertyId,
    "value": U.UIA_ValueValuePropertyId,
    "readonly": U.UIA_ValueIsReadOnlyPropertyId,
    "range": U.UIA_RangeValueValuePropertyId,
    "toggle_state": U.UIA_ToggleToggleStatePropertyId,
    "ec_state": U.UIA_ExpandCollapseExpandCollapseStatePropertyId,
    "selected": U.UIA_SelectionItemIsSelectedPropertyId,
    "runtime_id": U.UIA_RuntimeIdPropertyId,
    "invoke": U.UIA_IsInvokePatternAvailablePropertyId,
    "valuep": U.UIA_IsValuePatternAvailablePropertyId,
    "togglep": U.UIA_IsTogglePatternAvailablePropertyId,
    "selectp": U.UIA_IsSelectionItemPatternAvailablePropertyId,
    "expandp": U.UIA_IsExpandCollapsePatternAvailablePropertyId,
    "scrollp": U.UIA_IsScrollPatternAvailablePropertyId,
    "rangep": U.UIA_IsRangeValuePatternAvailablePropertyId,
}

_uia = None
_cache = None


def _client():
    global _uia, _cache
    if _uia is None:
        _uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation6)
        try:
            _uia.TransactionTimeout = 10_000   # ms; a hung app must not hang the probe
            _uia.ConnectionTimeout = 5_000
        except comtypes.COMError:
            pass
        cr = _uia.CreateCacheRequest()
        for pid in P.values():
            cr.AddProperty(pid)
        cr.TreeScope = U.TreeScope_Subtree
        cr.TreeFilter = _uia.ControlViewCondition
        cr.AutomationElementMode = U.AutomationElementMode_Full
        _cache = cr
    return _uia, _cache


def _get(el, key):
    try:
        return el.GetCachedPropertyValue(P[key])
    except comtypes.COMError:
        return None


def _to_element(el, ref: str, depth: int) -> Element:
    role = _ROLE.get(_get(el, "type"), "unknown")
    name = _get(el, "name") or ""
    states: list[str] = []
    actions: list[str] = []
    if _get(el, "focus"):
        states.append("focused")
    if _get(el, "offscreen"):
        states.append("offscreen")
    if _get(el, "enabled") is False:
        states.append("disabled")
    if _get(el, "password"):
        states.append("password")
    value = ""
    if _get(el, "valuep"):
        value = _get(el, "value") or ""
        if not _get(el, "readonly"):
            actions.append("set_value")
    if _get(el, "rangep"):
        rv = _get(el, "range")
        value = value or ("" if rv is None else f"{rv:g}")
        actions.append("set_range")
    if _get(el, "invoke"):
        actions.insert(0, "invoke")
    if _get(el, "togglep"):
        actions.append("toggle")
        if _get(el, "toggle_state") == 1:
            states.append("checked")
    if _get(el, "selectp"):
        actions.append("select")
        if _get(el, "selected"):
            states.append("selected")
    if _get(el, "expandp"):
        actions.append("expand")
        ec = _get(el, "ec_state")
        if ec in (1, 2):
            states.append("expanded")
        elif ec == 0:
            states.append("collapsed")
    if _get(el, "scrollp"):
        actions.append("scroll")
    rect = _get(el, "rect")
    bbox = tuple(int(v) for v in rect) if rect and len(rect) == 4 else None
    return Element(ref=ref, role=role, name=str(name), value=str(value), states=states,
                   actions=actions, bbox=bbox, depth=depth, native=_get(el, "runtime_id"))


_live: dict[str, object] = {}    # ref -> IUIAutomationElement from the latest tree(), for actions


def invoke(ref: str) -> str:
    """A3: press an element from the latest snapshot through its UIA pattern (no coordinates)."""
    el = _live.get(ref)
    if el is None:
        raise KeyError(f"{ref} is not in the latest UIA snapshot; take a new snapshot")
    for pid, iface, call in ((U.UIA_InvokePatternId, U.IUIAutomationInvokePattern, "Invoke"),
                             (U.UIA_TogglePatternId, U.IUIAutomationTogglePattern, "Toggle"),
                             (U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern, "Select"),
                             (U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern, "Expand")):
        try:
            pat = el.GetCurrentPattern(pid)
        except comtypes.COMError:
            continue
        if pat:
            getattr(pat.QueryInterface(iface), call)()
            return call.lower()
    raise RuntimeError(f"{ref} supports no invoke/toggle/select/expand pattern")


def tree(hwnd: int) -> list[Element]:
    """Pre-order list of every control-view element under the window."""
    uia, cr = _client()
    root = uia.ElementFromHandleBuildCache(hwnd, cr)
    out: list[Element] = []
    _live.clear()

    def walk(el, depth):
        out.append(_to_element(el, f"e{len(out) + 1}", depth))
        _live[out[-1].ref] = el
        try:
            kids = el.GetCachedChildren()
        except comtypes.COMError:
            return
        if not kids:
            return
        for i in range(kids.Length):
            walk(kids.GetElement(i), depth + 1)

    walk(root, 0)
    return out
