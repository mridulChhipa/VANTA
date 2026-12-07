# VANTA: Plan B, tonight's submission build

Approved 2026-12-07. Built entirely inside `submission/`. The roadmap is in `../PLAN.md`.

Rules for both plans once coding starts: one milestone at a time, then stop and say what to run and what to look at. No image goes to any cloud API without your approval for that specific run. Keys live in `.env`, which is gitignored. Captured screen and voice data live under `data/`, also gitignored. Ask before anything over 200 MB or anything that stays resident. Every stage is timestamped, and nothing is optimised before it is measured.

**Environment:** its own new conda env, `conda create -p D:\envs\vanta-submit python=3.12`. Nothing goes into `base` or the global Python. Packages are installed with `uv pip` into that env and pinned in `submission/requirements.lock`. CUDA libraries (cuDNN 9, cuBLAS 12) come from conda-forge inside the env, after asking (about 1 GB). Every command assumes `conda activate D:\envs\vanta-submit` and is run from `submission/`.

Follows SPEC "Today's submission build" exactly. It has its own `submission/pyproject.toml` and `requirements.lock`, in its own new conda env `D:\envs\vanta-submit` (Python 3.12). The spec's own prompt says "uv" and "no new frameworks"; your instruction to use conda overrides it for the env, and uv stays the installer. Each step ends with a stop: what to run and what to look at. The spec's time boxes and fallbacks apply.
- If a block overruns by 30 minutes, drop its stretch items.
- The video and form slots don't move.
- Times are from the SPEC (IST); if we start late, the buffer and polish slots shrink first.

```
submission/          # code lives in vanta_demo/: a top-level platform/ would shadow the stdlib "platform" module
  pyproject.toml  .env.example  README.md  config/aliases.yaml
  vanta_demo/ core/ (observation, tokens, trace)   platform/windows/ (uia, audio, windows, ocr, input)
  lab/ (o1, o3, o5, o7, report)   voice/   agent/   hud/   eval/   data/ (gitignored)
```

| Step | Box | Work | Fallback | You run → inspect |
|---|---|---|---|---|
| B0 | 30 min | Create the `D:\envs\vanta-submit` conda env; check Python, GPU and CUDA, Comet path; Comet CDP with `--user-data-dir=submission/data/agent-profile`; Groq and Gemini keys | Comet port fails after 20 min → Chrome with a separate profile | `conda activate D:\envs\vanta-submit`, then `python -m vanta_demo.doctor` |
| B1 | (in B0) | Skeleton, aliases config, `.env.example`, `.gitignore` | none | tree listing |
| B2 | 90 min | Probes O1, O3 (comtypes cached tree), O5 (raw CDP AX tree), O7 (Windows OCR). Scenarios: YouTube in Comet, Explorer, VS Code. Writes llm.txt and metrics.json. One HTML report with tokens (o200k) and capture ms | Drop the variants; keep one serializer per channel | `python -m vanta_demo.lab.run --all` → open `data/report.html` |
| B3 | 105 min | openWakeWord "hey jarvis", Silero VAD (ONNX), faster-whisper on GPU, rule router, 5 intents: alias folder (D1), pycaw device volume (D2), VS Code recent workspace from `state.vscdb` (D3), focus window, dictate via Unicode SendInput, no Enter (D6). pyttsx3, mic muted while speaking | CUDA over 30 min → Groq whisper-large-v3-turbo | `python -m vanta_demo.voice.listen` → speak D1, D2, D3, D6 |
| B4 | (in B3) | tkinter always-on-top HUD: transcript, route, per-stage ms, tokens | none | HUD visible while speaking |
| B5 | 105 min | Agent: Groq gpt-oss-120b tool loop → gpt-oss-20b or qwen3.8-27b on 429 → gemini-3.5-flash-lite. Tools: browser snapshot, navigate, click, type, media (`#movie_player.setVolume(50)`), uia_snapshot, uia_invoke. Spoken confirmation before send or delete | Drop the UIA tools from the agent | Say D4, then D5 → the HUD shows the steps |
| B6 | 15 min | Eval: D1–D6 pass/fail and per-stage latency | Manual checklist | `python -m vanta_demo.eval.demo` |
| B7 | 45 min | README per the SPEC outline, a mermaid architecture diagram, the latency table, a report screenshot. **You** push (Question 1 in `../PLAN.md` decides the repo shape: only `submission/`, or the whole VANTA repo) | none | README renders on GitHub |
| B8 | 75 min | You record the video and submit the form | none | Form submitted |

Plan B never sends screenshots anywhere. The report and captures stay in `submission/data/` and are never committed or published.


## Verification

- `pytest` passes, including redaction tests: seeded secrets must never appear in llm.txt.
- `python -m vanta_demo.eval.demo` shows D1–D6 passing on camera, and the HUD shows simple commands under 1.5 s.
