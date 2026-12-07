"""Self-contained HTML report: per scenario, every channel's llm.txt side by side with its metrics.
Local file only (it contains your screen's text). No external assets."""
from __future__ import annotations

import html
import json

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1d1b;--mut:#6b6a66;--line:#e4e1da;--card:#fff;--hit:#e6f2ea;--hitfg:#1f6b3a;
--miss:#f7e9e6;--missfg:#9a3b2a;--best:#fff3c4;--acc:#2f5bd3}
@media (prefers-color-scheme:dark){:root{--bg:#161614;--fg:#ecebe6;--mut:#9b9a94;--line:#33322e;--card:#1f1f1c;
--hit:#1d3326;--hitfg:#8fd3a6;--miss:#3a2420;--missfg:#f0a493;--best:#4a3f12;--acc:#8fa8ff}}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg)}
header{padding:28px 32px 8px}h1{font-size:22px;margin:0 0 4px}header p{margin:0;color:var(--mut);max-width:900px}
section{padding:12px 32px 28px;border-top:1px solid var(--line);margin-top:16px}h2{font-size:18px;margin:12px 0 2px}
.sub{color:var(--mut);margin:0 0 12px}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);font-variant-numeric:tabular-nums}
th,td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{font-weight:600;color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.03em}
td:first-child,th:first-child,td:nth-child(2),th:nth-child(2){text-align:left}
td.best{background:var(--best);font-weight:600}
.cols{display:grid;grid-template-columns:repeat(var(--n),minmax(320px,1fr));gap:12px;margin-top:14px;overflow-x:auto}
.col{background:var(--card);border:1px solid var(--line);border-radius:8px;display:flex;flex-direction:column;min-width:0}
.col h3{margin:0;padding:10px 12px 4px;font-size:15px}.col .lbl{color:var(--mut);font-size:12px;padding:0 12px}
.col select{margin:8px 12px;font:inherit;padding:3px 6px;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px}
.stats{padding:0 12px 6px;font-size:12px;color:var(--mut)}.stats b{color:var(--fg)}
pre{margin:0;padding:10px 12px;height:520px;overflow:auto;font:12px/1.45 ui-monospace,Consolas,monospace;
border-top:1px solid var(--line);white-space:pre;tab-size:2}
.tg{padding:8px 12px;border-top:1px solid var(--line);font-size:12px;display:flex;flex-wrap:wrap;gap:4px}
.tg span{padding:1px 6px;border-radius:4px}.h{background:var(--hit);color:var(--hitfg)}.m{background:var(--miss);color:var(--missfg)}
.skip{padding:12px;color:var(--mut)}.note{font-size:12px;color:var(--mut);padding:4px 12px}
footer{padding:16px 32px 40px;color:var(--mut);font-size:12px}
"""

JS = """
document.querySelectorAll('.col select').forEach(s=>s.addEventListener('change',e=>{
  const col=e.target.closest('.col');col.querySelectorAll('[data-v]').forEach(x=>x.hidden=x.dataset.v!==e.target.value);}));
"""

COLS = [("tokens", "Tokens", min), ("capture_ms_cold", "Cold ms", min), ("capture_ms", "Warm p50 ms", min),
        ("capture_ms_p95", "Warm p95 ms", min), ("pruned_elements", "Elements kept", None),
        ("raw_elements", "Raw", None), ("actionable_share", "Actionable", max), ("target_recall", "Target recall", max)]


def _fmt(key, v):
    if v is None:
        return "–"
    if key in ("actionable_share", "target_recall"):
        return f"{v:.0%}"
    if isinstance(v, float):
        return f"{v:,.0f}" if v >= 10 else f"{v:.1f}"
    return f"{v:,}"


def _table(obs: list[dict]) -> str:
    best = {}
    for key, _, fn in COLS:
        vals = [o[key] for o in obs if o.get(key) is not None]
        if fn and vals:
            best[key] = fn(vals)
    rows = []
    for o in obs:
        tds = "".join(
            f'<td class="{"best" if key in best and o.get(key) == best[key] else ""}">{_fmt(key, o.get(key))}</td>'
            for key, _, _ in COLS)
        rows.append(f"<tr><td>{o['channel']} · {html.escape(o['label'])}</td><td>{o['variant']}</td>{tds}</tr>")
    head = "".join(f"<th>{t}</th>" for _, t, _ in COLS)
    return f"<table><tr><th>Channel</th><th>Variant</th>{head}</tr>{''.join(rows)}</table>"


def _columns(scn: dict) -> str:
    by_ch: dict[str, list[dict]] = {}
    for o in scn["observations"]:
        by_ch.setdefault(o["channel"], []).append(o)
    cols = []
    for ch in sorted(set(by_ch) | set(scn["skipped"])):
        if ch not in by_ch:
            cols.append(f'<div class="col"><h3>{ch}</h3><div class="skip">Not captured: '
                        f'{html.escape(str(scn["skipped"][ch]))}</div></div>')
            continue
        vs = by_ch[ch]
        opts = "".join(f'<option value="{o["variant"]}">{o["variant"]} · {o["tokens"]:,} tok</option>' for o in vs)
        bodies = []
        for i, o in enumerate(vs):
            hidden = "" if i == 0 else " hidden"
            tg = "".join(f'<span class="h">✓ {html.escape(t)}</span>' for t in o["targets_hit"]) + \
                 "".join(f'<span class="m">✗ {html.escape(t)}</span>' for t in o["targets_missed"])
            red = ", ".join(f'{r["kind"]}×{r["count"]}' for r in o["redactions"]) or "none"
            notes = "".join(f'<div class="note">{html.escape(n)}</div>' for n in o["notes"])
            bodies.append(
                f'<div data-v="{o["variant"]}"{hidden}><div class="stats"><b>{o["tokens"]:,}</b> tokens · '
                f'cold <b>{o["capture_ms_cold"]:,.0f}</b> ms · warm <b>{o["capture_ms"]:,.0f}</b> ms · '
                f'{o["pruned_elements"]:,}/{o["raw_elements"]:,} elements · actionable '
                f'<b>{o["actionable_share"]:.0%}</b> · redactions: {red}</div>{notes}'
                f'<pre>{html.escape(o["llm_text"])}</pre>'
                + (f'<div class="tg">{tg}</div>' if tg else "") + "</div>")
        cols.append(f'<div class="col"><h3>{ch}</h3><div class="lbl">{html.escape(vs[0]["label"])}</div>'
                    f'<select>{opts}</select>{"".join(bodies)}</div>')
    return f'<div class="cols" style="--n:{len(cols)}">{"".join(cols)}</div>'


def build(results: dict, run_id: str) -> str:
    secs = []
    for name, scn in results.items():
        n_t = len(scn["targets"])
        secs.append(f'<section><h2>{html.escape(scn["title"])}</h2>'
                    f'<p class="sub">Scenario <code>{name}</code> · {n_t} hand-labelled targets. '
                    f'Highlighted cells are the best value in each column.</p>'
                    + (_table(scn["observations"]) if scn["observations"] else "<p>No observations.</p>")
                    + _columns(scn) + "</section>")
    return (f"<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Perception Lab · {run_id}</title>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>"
            f"<header><h1>Perception Lab: what the LLM would see</h1><p>Each column is the exact text "
            f"(<code>llm.txt</code>) one observation channel would send to the model for the same screen, after "
            f"pruning and redaction. Tokens are counted with o200k (gpt-oss). Run <code>{run_id}</code>.</p></header>"
            + "".join(secs) +
            f"<footer>Local report: contains your screen's text. Do not publish.</footer><script>{JS}</script></body></html>")
