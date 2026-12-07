"""B5 agent path: an LLM tool loop for commands the fast path can't handle (D4, D5, ...).

Providers: Groq (if GROQ_API_KEY is set) then Gemini, through their OpenAI-compatible endpoints.
Measured on this free tier: gemini-3.5-flash-lite answers a tool call in ~1.2-1.3 s; gemini-3.8-flash
timed out (20 s) or returned 503 on every call, so it is last in the chain.
On a rate-limit or server error it fails over to the next model at once (never waits and retries).
Narration ("On it.") starts immediately and never blocks actions. Risky clicks need a spoken yes.
"""
from __future__ import annotations

import json
import os
import re
import time

from openai import APIStatusError, APITimeoutError, APIConnectionError, OpenAI

from ..fastpath.intents import Result
from ..platform.windows import uia, windows
from . import browser_tools as bt

MAX_STEPS = 10
TOOL_RESULT_CAP = 8000           # chars per tool result kept in context

SYSTEM = """You are VANTA, a hands-free voice agent on the user's Windows laptop. The user spoke a command.
Browser tools act in a separate "agent profile" Comet browser (not the user's main profile, no sign-ins).
Work in as few steps as possible:
- YouTube search: browser_navigate to https://www.youtube.com/results?search_query=<words joined by +>,
  (it returns the page snapshot), then browser_click the first real video link (role link whose name is a
  video title), then done.
- Volume, play, pause on a web video: browser_media. It controls the page's own player, never the Windows mixer.
  "Set the YouTube volume to 50%" means browser_media(action="set_volume", value=50).
- Element refs (e12) are valid only from the most recent snapshot. Never invent refs.
- uia_snapshot / uia_invoke act on the focused desktop window through Windows UI Automation.
- Never send messages, post, delete, buy or pay unless the tool result says the user confirmed.
Finish by calling done(say=...) with ONE short sentence to speak aloud (no markdown, no URLs)."""

TOOLS = [
    {"name": "browser_snapshot", "description": "List the current agent-browser tab's tabs, media state and interactive elements with refs.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "browser_navigate", "description": "Open a URL in the agent browser (current tab, or a new tab). Returns the new page's snapshot.",
     "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "new_tab": {"type": "boolean"}}, "required": ["url"]}},
    {"name": "browser_click", "description": "Click an element by ref from the latest browser_snapshot.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
    {"name": "browser_type", "description": "Type text into an input by ref; submit=true presses Enter.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "text": {"type": "string"},
                                                     "submit": {"type": "boolean"}}, "required": ["ref", "text"]}},
    {"name": "browser_media", "description": "Control the web page's video player: play, pause, mute, unmute, set_volume (value 0-100), seek (value seconds).",
     "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["play", "pause", "mute", "unmute", "set_volume", "seek"]},
                                                     "value": {"type": "number"}}, "required": ["action"]}},
    {"name": "uia_snapshot", "description": "Interactive elements of the focused desktop window (Windows UI Automation), with refs.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "uia_invoke", "description": "Press/toggle/select/expand an element by ref from the latest uia_snapshot.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}},
    {"name": "done", "description": "Finish. `say` is one short sentence spoken to the user.",
     "parameters": {"type": "object", "properties": {"say": {"type": "string"}}, "required": ["say"]}},
]

UIA_TOOLS = {"uia_snapshot", "uia_invoke"}


def _uia_allowed(prov: str) -> bool:
    """UIA snapshots carry the text of ANY focused desktop window (mail, code, chats). Gemini's free tier
    may train on prompts, so these tools are offered to Gemini only if VANTA_UIA_TO_GEMINI=1 in .env."""
    return prov != "gemini" or os.environ.get("VANTA_UIA_TO_GEMINI") == "1"


RISKY = re.compile(r"(?i)\b(send|post|delete|remove|buy|pay|checkout|place order|purchase|transfer|unsubscribe|submit)\b")


def _providers() -> list[tuple[str, OpenAI, str]]:
    out = []
    if os.environ.get("GROQ_API_KEY"):
        g = OpenAI(api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1",
                   timeout=15, max_retries=0)
        out += [("groq", g, "openai/gpt-oss-120b"), ("groq", g, "openai/gpt-oss-20b")]
    if os.environ.get("GEMINI_API_KEY"):
        gm = OpenAI(api_key=os.environ["GEMINI_API_KEY"], base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                    timeout=20, max_retries=0)
        out += [("gemini", gm, m) for m in os.environ.get("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.8-flash").split(",")]
    if not out:
        raise RuntimeError("no LLM key: set GEMINI_API_KEY or GROQ_API_KEY in .env")
    return out


def _uia_snapshot() -> str:
    import win32gui
    hwnd = win32gui.GetForegroundWindow()
    title = win32gui.GetWindowText(hwnd)
    els = [e for e in uia.tree(hwnd) if e.actions and "offscreen" not in e.states and "disabled" not in e.states]
    from ..core import redact, serialize
    return redact.redact_text(f'# Focused window "{title}"\n' + serialize.compact(els[:150]))


def _run_tool(name: str, args: dict, asst, prov: str) -> str:
    if name in UIA_TOOLS and not _uia_allowed(prov):
        return "REFUSED: desktop window contents are not sent to this provider. Use the browser tools."
    if name == "browser_snapshot":
        return bt.browser_snapshot()
    if name == "browser_navigate":
        return bt.browser_navigate(args["url"], bool(args.get("new_tab")))
    if name == "browser_click":
        ref = args["ref"]
        line = next((ln for ln in bt._state.get("last_lines", []) if ln.startswith(ref + " ")), "")
        m = re.search(r'"([^"]*)"', line)
        label = m.group(1) if m else ref
        if RISKY.search(label) and not asst.confirm(f"Should I click {label}?"):   # safety gate
            return "NOT CLICKED: the user did not confirm."
        return bt.browser_click(ref)
    if name == "browser_type":
        return bt.browser_type(args["ref"], args["text"], bool(args.get("submit")))
    if name == "browser_media":
        return bt.browser_media(args["action"], args.get("value"))
    if name == "uia_snapshot":
        return _uia_snapshot()
    if name == "uia_invoke":
        return f"{uia.invoke(args['ref'])} done on {args['ref']}"
    raise KeyError(f"unknown tool {name}")


def handle(text: str, tr, asst) -> Result:
    asst.speaker.say("On it.")                       # first words within a second; never blocks the actions
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
    providers = _providers()
    pi = 0
    steps, tok_in, tok_out = [], 0, 0
    say, ok = None, False
    for step in range(MAX_STEPS):
        while True:
            prov, client, model = providers[pi]
            t = time.perf_counter()
            try:
                tools = [{"type": "function", "function": t} for t in TOOLS
                         if t["name"] not in UIA_TOOLS or _uia_allowed(prov)]
                r = client.chat.completions.create(model=model, messages=msgs, tools=tools, tool_choice="auto")
                break
            except (APIStatusError, APITimeoutError, APIConnectionError) as e:
                code = getattr(e, "status_code", None)
                steps.append({"llm_error": f"{prov}/{model}: {code or type(e).__name__}", "ms": round((time.perf_counter() - t) * 1000)})
                if pi + 1 >= len(providers):
                    tr.data.update({"agent_steps": steps})
                    return Result(False, "The language model isn't available right now.", {"steps": steps})
                pi += 1                                  # fail over at once on any error; never wait and retry
        llm_ms = (time.perf_counter() - t) * 1000
        if step == 0:
            tr.mark("first_llm")
        u = r.usage
        tok_in += getattr(u, "prompt_tokens", 0) or 0
        tok_out += getattr(u, "completion_tokens", 0) or 0
        m = r.choices[0].message
        msgs.append(m.model_dump(exclude_none=True))     # keeps provider extras (e.g. Gemini thought signatures)
        calls = m.tool_calls or []
        if not calls:
            say, ok = (m.content or "Done.").strip(), True
            steps.append({"model": f"{prov}/{model}", "llm_ms": round(llm_ms), "final": True})
            break
        finished = False
        for c in calls:
            name = c.function.name
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            if name == "done":
                say, ok, finished = args.get("say") or "Done.", True, True
                steps.append({"model": f"{prov}/{model}", "llm_ms": round(llm_ms), "tool": "done"})
                msgs.append({"role": "tool", "tool_call_id": c.id, "content": "ok"})
                continue
            asst.post(route=f"AGENT · {model} · step {step + 1}: {name} {json.dumps(args)[:70]}",
                      timing=f"tokens in {tok_in:,} · out {tok_out:,}")
            ta = time.perf_counter()
            try:
                out = _run_tool(name, args, asst, prov)
            except Exception as e:  # noqa: BLE001  (the model sees the error and can recover)
                out = f"ERROR {type(e).__name__}: {e}"
            if name == "browser_snapshot":
                bt._state["last_lines"] = out.splitlines()
            steps.append({"model": f"{prov}/{model}", "llm_ms": round(llm_ms), "tool": name, "args": args,
                          "tool_ms": round((time.perf_counter() - ta) * 1000), "result_chars": len(out),
                          "error": out[:160] if out.startswith("ERROR") else None})
            msgs.append({"role": "tool", "tool_call_id": c.id, "content": out[:TOOL_RESULT_CAP]})
            llm_ms = 0
        if finished:
            break
    else:
        say = "I couldn't finish that within ten steps."
    tr.data.update({"agent_steps": steps, "tokens_in": tok_in, "tokens_out": tok_out})
    asst.post(timing=f"tokens in {tok_in:,} · out {tok_out:,} · {len(steps)} steps")
    return Result(ok, say, {"steps": len(steps), "tokens_in": tok_in, "tokens_out": tok_out})
