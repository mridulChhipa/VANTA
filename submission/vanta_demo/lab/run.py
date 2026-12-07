"""Perception Lab mini runner.

    python -m vanta_demo.lab.run --all                 # every scenario whose window is open
    python -m vanta_demo.lab.run --scenario explorer --channels O3,O7 -n 5

Writes data/captures/<run>/<scenario>/<channel>/{raw.json, <variant>/llm.txt, <variant>/metrics.json}
and the side-by-side report data/report.html. Nothing leaves the machine.
"""
from __future__ import annotations

from ..platform.windows import com  # noqa: F401

import argparse
import sys
import copy
import json
import re
import statistics
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import yaml

from ..core import redact, tokens
from ..core.observation import Observation
from . import report
from .probes import PROBES, Raw

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def load_scenarios() -> dict:
    return yaml.safe_load((ROOT / "config" / "scenarios.yaml").read_text(encoding="utf-8"))


def score_targets(targets: list[dict], kept) -> tuple[list[str], list[str]]:
    hit, miss = [], []
    for t in targets:
        role_rx = re.compile(f"^(?:{t['role']})$", re.I) if t.get("role") else None
        name_rx = re.compile(t["name"])
        ok = any((role_rx is None or role_rx.match(e.role)) and (name_rx.search(e.name) or name_rx.search(e.value))
                 for e in kept)
        (hit if ok else miss).append(t["id"])
    return hit, miss


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(0.95 * (len(xs) - 1)))]


def run_channel(probe, scn_name: str, scn: dict, n: int, out_dir: Path) -> list[Observation]:
    runs: list[tuple[float, int]] = []
    raw: Raw | None = None
    err = None
    for _ in range(n):
        t = time.perf_counter()
        try:
            raw = probe.capture(scn)
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
            break
        runs.append(((time.perf_counter() - t) * 1000, len(raw.elements)))
    ch_dir = out_dir / probe.channel
    ch_dir.mkdir(parents=True, exist_ok=True)
    if raw is None:
        (ch_dir / "error.txt").write_text(err or "no capture", encoding="utf-8")
        print(f"  {probe.channel}: ERROR {err}")
        return []
    ms = [r[0] for r in runs]
    cold, warm = ms[0], (ms[1:] or ms)
    (ch_dir / "raw.json").write_text(json.dumps({
        "runs_ms_and_elements": runs, "extra": raw.extra, "notes": raw.notes,
        "elements": [{**asdict(e), "native": repr(e.native)} for e in raw.elements]},
        indent=1, ensure_ascii=False, default=str), encoding="utf-8")

    obs: list[Observation] = []
    for vname, vfn in probe.variants.items():
        r = copy.deepcopy(raw)
        counter: Counter = Counter()
        redact.redact_elements(r.elements, counter)
        t = time.perf_counter()
        text, kept = vfn(r)
        ser_ms = (time.perf_counter() - t) * 1000
        text = redact.redact_text(text, counter)
        hit, miss = score_targets(scn.get("targets", []), kept) if probe.channel != "O1" else ([], [])
        n_targets = len(hit) + len(miss)
        o = Observation(
            channel=probe.channel, variant=vname, scenario=scn_name,
            captured_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            capture_ms=round(statistics.median(warm), 1), capture_ms_cold=round(cold, 1),
            capture_ms_p95=round(p95(warm), 1), serialize_ms=round(ser_ms, 2),
            tokens=tokens.count(text), raw_elements=len(raw.elements), pruned_elements=len(kept),
            actionable_share=round(sum(1 for e in kept if e.actions) / len(kept), 3) if kept else 0.0,
            target_recall=round(len(hit) / n_targets, 3) if n_targets else None,
            targets_hit=hit, targets_missed=miss, llm_text=text,
            redactions=redact.as_list(counter), notes=list(raw.notes))
        if len({c for _, c in runs}) > 1:
            o.notes.append(f"element count changed across runs: {[c for _, c in runs]}. The app turned its "
                           "accessibility tree on lazily, so the cold run saw less than the warm runs.")
        vdir = ch_dir / vname
        vdir.mkdir(exist_ok=True)
        (vdir / "llm.txt").write_text(text, encoding="utf-8")
        (vdir / "metrics.json").write_text(json.dumps(o.metrics(), indent=1, ensure_ascii=False), encoding="utf-8")
        obs.append(o)
        rec = "-" if o.target_recall is None else f"{o.target_recall:.0%}"
        print(f"  {probe.channel} {vname:<20} {o.tokens:>6} tok  cold {cold:>7.0f} ms  warm p50 {o.capture_ms:>6.0f} ms"
              f"  els {o.pruned_elements:>5}/{o.raw_elements:<5} act {o.actionable_share:.0%}  recall {rec}")
    return obs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--scenario", action="append", default=[])
    ap.add_argument("--channels", default="O1,O3,O5,O7")
    ap.add_argument("-n", type=int, default=5, help="captures per channel (first is cold)")
    a = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):   # piped output on Windows defaults to cp1252
        stream.reconfigure(encoding="utf-8", errors="replace")

    scenarios = load_scenarios()
    names = list(scenarios) if a.all or not a.scenario else a.scenario
    channels = [c.strip().upper() for c in a.channels.split(",")]
    run_dir = DATA / "captures" / time.strftime("%Y%m%d-%H%M%S")
    results: dict[str, dict] = {}
    for name in names:
        scn = scenarios[name]
        print(f"\n== {name}: {scn['title']}")
        results[name] = {"title": scn["title"], "targets": [t["id"] for t in scn.get("targets", [])],
                         "observations": [], "skipped": {}}
        for ch in channels:
            probe = PROBES[ch]
            why = probe.applicable(scn)
            if why:
                print(f"  {ch}: skipped ({why})")
                results[name]["skipped"][ch] = why
                continue
            results[name]["observations"] += [
                {**o.metrics(), "llm_text": o.llm_text, "label": probe.label}
                for o in run_channel(probe, name, scn, a.n, run_dir / name)]
            if not any(o["channel"] == ch for o in results[name]["observations"]):
                results[name]["skipped"][ch] = (run_dir / name / ch / "error.txt").read_text(encoding="utf-8") \
                    if (run_dir / name / ch / "error.txt").exists() else "failed"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    html = report.build(results, run_dir.name)
    for p in (run_dir / "report.html", DATA / "report.html"):
        p.write_text(html, encoding="utf-8")
    print(f"\nReport: {DATA / 'report.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
