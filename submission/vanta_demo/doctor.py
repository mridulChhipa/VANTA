"""B0 doctor: checks the machine is ready for tonight's build. Stdlib only.

Run:  conda activate D:\\envs\\vanta-submit
      python -m vanta_demo.doctor            (add --no-cdp to skip launching Comet)

Writes data/doctor.json. Sends no screen data anywhere: the only network calls
are model-list requests to Groq and Gemini, to check the keys in .env.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # submission/
DATA = ROOT / "data"
EXPECTED_ENV = "vanta-submit"

WANTED_GROQ = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "whisper-large-v3-turbo"]
WANTED_GEMINI = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = os.path.expandvars(v.strip().strip('"'))
    return env


def check(name: str, fn, results: list[dict]) -> None:
    t0 = time.perf_counter()
    try:
        status, detail = fn()
    except Exception as e:  # a doctor must never crash on one check
        status, detail = "fail", f"{type(e).__name__}: {e}"
    ms = round((time.perf_counter() - t0) * 1000)
    results.append({"check": name, "status": status, "ms": ms, "detail": detail})
    print(f"[{status:^5}] {name:<22} {ms:>6} ms  {detail}")


# ---------------------------------------------------------------- checks

def c_env():
    prefix = sys.prefix
    ok = Path(prefix).name == EXPECTED_ENV
    return ("ok" if ok else "fail"), f"python {sys.version.split()[0]} at {prefix}"


def c_gpu():
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used", "--format=csv,noheader"],
        capture_output=True, text=True, timeout=10,
    )
    if out.returncode != 0:
        return "fail", out.stderr.strip() or "nvidia-smi failed"
    return "ok", out.stdout.strip()


def c_cuda_dlls():
    found, missing = [], []
    for dll in ["cublas64_12.dll", "cudnn64_9.dll"]:
        try:
            ctypes.WinDLL(dll)
            found.append(dll)
        except OSError:
            missing.append(dll)
    if missing:
        return "warn", f"missing {missing} (expected until B3: conda-forge install inside this env, after you approve ~1 GB)"
    return "ok", f"loaded {found}"


def comet_exe(env: dict[str, str]) -> Path:
    p = env.get("COMET_EXE") or os.path.expandvars(r"%LOCALAPPDATA%\Perplexity\Comet\Application\comet.exe")
    return Path(p)


def c_comet(env):
    exe = comet_exe(env)
    if not exe.exists():
        return "fail", f"not found: {exe}"
    versions = [d.name for d in exe.parent.iterdir() if d.is_dir() and d.name[:1].isdigit()]
    return "ok", f"{exe} version {', '.join(versions) or '?'}"


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def c_cdp(env):
    """Launch Comet on a SEPARATE profile with a debugging port; read /json/version; close it."""
    exe = comet_exe(env)
    port = int(env.get("CDP_PORT", "9333"))
    if not port_free(port):
        return "fail", f"port {port} already in use; close whatever holds it or set CDP_PORT"
    profile = DATA / "agent-profile"
    profile.mkdir(parents=True, exist_ok=True)
    args = [str(exe), f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check", "about:blank"]
    t0 = time.perf_counter()
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    info, err = None, None
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as r:
                    info = json.load(r)
                    break
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
                err = e
                time.sleep(0.25)
        ready_ms = round((time.perf_counter() - t0) * 1000)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    if not info:
        return "fail", f"no CDP on port {port} within 20 s ({err}); fallback per spec: Chrome with a separate profile"
    return "ok", (f"CDP up in {ready_ms} ms on separate profile: {info.get('Browser')} "
                  f"protocol {info.get('Protocol-Version')}")


def http_json(url: str, headers: dict[str, str]) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def c_groq(env):
    key = env.get("GROQ_API_KEY")
    if not key:
        return "warn", "GROQ_API_KEY not set in .env"
    code, body = http_json("https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {key}"})
    if code != 200:
        return "fail", f"HTTP {code}"
    ids = {m.get("id") for m in body.get("data", [])}
    have = [m for m in WANTED_GROQ if m in ids]
    lack = [m for m in WANTED_GROQ if m not in ids]
    return ("ok" if not lack else "warn"), f"{len(ids)} models; has {have}; missing {lack}"


def c_gemini(env):
    key = env.get("GEMINI_API_KEY")
    if not key:
        return "warn", "GEMINI_API_KEY not set in .env"
    code, body = http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                           {"x-goog-api-key": key})
    if code != 200:
        return "fail", f"HTTP {code}"
    ids = {m.get("name", "").removeprefix("models/") for m in body.get("models", [])}
    have = [m for m in WANTED_GEMINI if m in ids]
    lack = [m for m in WANTED_GEMINI if m not in ids]
    return ("ok" if have else "warn"), f"{len(ids)} models; has {have}; missing {lack}"


def c_ocr_langs():
    ps = ("[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null;"
          "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20)
    langs = [l.strip() for l in out.stdout.splitlines() if l.strip()]
    if not langs:
        return "fail", f"no OCR languages ({out.stderr.strip()[:120]})"
    return ("ok" if any(l.lower().startswith("en") for l in langs) else "warn"), f"{langs}"


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cdp", action="store_true", help="skip launching Comet")
    a = ap.parse_args()

    env = {**load_env(ROOT / ".env")}
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "COMET_EXE", "CDP_PORT"):
        if k in os.environ and k not in env:
            env[k] = os.environ[k]

    results: list[dict] = []
    check("conda env", c_env, results)
    check("gpu", c_gpu, results)
    check("cuda dlls", c_cuda_dlls, results)
    check("comet install", lambda: c_comet(env), results)
    if not a.no_cdp:
        check("comet cdp (agent prof)", lambda: c_cdp(env), results)
    check("groq key", lambda: c_groq(env), results)
    check("gemini key", lambda: c_gemini(env), results)
    check("windows ocr langs", c_ocr_langs, results)

    DATA.mkdir(exist_ok=True)
    out = DATA / "doctor.json"
    out.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "results": results}, indent=2))
    fails = sum(r["status"] == "fail" for r in results)
    print(f"\n{fails} fail(s). Wrote {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
