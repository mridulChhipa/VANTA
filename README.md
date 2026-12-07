# VANTA: a hands-free voice layer for Windows

Say "Hey Jarvis, open my courses folder" and the folder opens in under a second. Say "play lofi music on YouTube in Comet" and an agent finds a video and starts it. No keyboard, no mouse. Hands-free control matters most for people who can't easily use a keyboard or mouse. This is a working prototype, not a product.

**Demo video:** _link coming_ · **Spec:** [docs/SPEC.md](docs/SPEC.md) · **Roadmap:** [PLAN.md](PLAN.md) · **Tonight's build plan:** [submission/PLAN.md](submission/PLAN.md)

Six real tasks run end to end, by voice:

| # | You say | Path | What happens |
|---|---|---|---|
| D1 | "Open my courses folder" | fast | Opens the folder your alias points to |
| D2 | "Set speaker volume to 3%" | fast | Sets that output device's volume through Core Audio and reads it back |
| D3 | "Open VS Code with the scrapers project" | fast | Finds the project among VS Code's recent workspaces and opens it |
| D4 | "Play lofi music on YouTube in Comet" | agent | Searches YouTube in the browser and clicks a real video |
| D5 | "Set the YouTube volume to 50%" | agent | Sets YouTube's own player volume, not the Windows mixer |
| D6 | "Type this into Claude Code: add retry logic to the scraper" | fast | Dictates a prompt into the tool that built this agent. It never presses Enter |

## The idea: decide what the agent sees, from evidence

Most desktop agents take a screenshot, send it to a vision model and click on coordinates. That is slow, costs many tokens, and sends your whole screen to the cloud. Windows already describes most screens as structured data: the UI Automation tree, the browser's accessibility tree, system APIs. The open question is **which channel to use for which app**, and you can't answer that without measuring.

So the first thing VANTA builds is a **Perception Lab**. It points four observation channels at the same screen and records exactly what each one would send to the model, with token counts, capture latency, and recall of hand-labelled targets (e.g. "the volume slider").

| Channel | Source | What the model gets |
|---|---|---|
| O1 | System APIs (Core Audio, Wi-Fi, battery, brightness) | Exact device state, about 170 tokens; no app content |
| O3 | Windows UI Automation tree, fetched in one cached cross-process call | Roles, names, states and actions for native apps |
| O5 | Chrome DevTools Protocol accessibility tree (separate agent profile) | Everything on a web page, including the video's JS state |
| O7 | Windows' built-in OCR of the window | Rendered text only: no roles, no actions |

No screenshot is sent anywhere. OCR runs locally, and the agent only ever sends text. Note that Gemini's free tier may use prompts to improve Google's products, so with Gemini the agent only sends page text from the agent browser profile, which has no sign-ins. The UI Automation tools, which would send the text of whatever desktop window has focus, are withheld from Gemini unless you set `VANTA_UIA_TO_GEMINI=1`.

## Architecture

```mermaid
flowchart LR
    mic[Mic] --> wake["Wake word<br/>openWakeWord 'hey jarvis' (ONNX, CPU)"]
    wake --> vad["Silero VAD (ONNX)<br/>500 ms endpoint"]
    vad --> stt["faster-whisper large-v3-turbo<br/>int8 on GPU"]
    stt --> router{"Rule router<br/>English + a little Hinglish"}
    router -- "folder, volume, VS Code,<br/>switch window, dictate" --> fast["Fast path<br/>direct OS calls, no LLM"]
    router -- "anything else" --> agent["Agent loop<br/>Gemini Flash-Lite tool calls<br/>(Groq first when its key is set)"]
    agent --> cdp["Browser tools over CDP<br/>snapshot · navigate · click · type · media"]
    agent --> uia["UI Automation tools<br/>snapshot · invoke"]
    cdp --> comet[("Comet, separate<br/>agent profile")]
    fast --> os[("Windows: Explorer, Core Audio,<br/>VS Code, SendInput")]
    uia --> os
    fast & agent --> tts["Reply: Windows voice (SAPI)<br/>mic muted while speaking"]
    fast & agent --> hud["HUD: transcript, route,<br/>per-stage ms, tokens"]
```

- **One core, platform adapters.** `vanta_demo/core` (observation record, tokens, redaction, traces) never imports Windows code. The Windows adapters live in `vanta_demo/platform/windows`.
- **The browser agent never touches your main browser profile.** It runs Comet with its own `--user-data-dir` on its own DevTools port, with no sign-ins.
- **Safety gate.** Before clicking anything labelled send, delete, buy, pay, post and similar, the agent asks out loud ("Should I click Send? Say yes or no.") and acts only on a spoken yes.
- **Redaction before the model sees anything.** Password fields are masked. API keys, emails, card numbers (Luhn-checked), phone numbers, PAN, Aadhaar (Verhoeff-checked) and OTPs are replaced in the text.
- **Every stage is timestamped** to `data/traces/*.jsonl`, and the HUD shows the numbers live.

## Perception Lab results

Three real scenarios on my laptop: a YouTube video playing in Comet, File Explorer, and VS Code. Each figure is from 5 warm captures plus 1 cold one. Only the metrics are shown here; the full local report also shows each channel's exact text, side by side.

![Perception Lab metrics: tokens, latency and target recall per channel and scenario](docs/img/perception-lab.png)

What the evidence says:

- **Web pages: O5 wins clearly.** The interactive-only DevTools snapshot found **all 10 YouTube targets in 1,333 tokens, captured in 79 ms** (warm). The full accessibility tree also gets 100%, but needs 10,931 tokens. UI Automation on the same Comet window found only 10–20%, because Chromium doesn't expose page content to it.
- **Native apps: O3 is fast and good enough.** Explorer reached 89% recall at about 2,700 tokens, captured in 91 ms. The interactive-only variant halves the tokens (1,490) for 78% recall. VS Code reached 75% in 26 ms. Electron builds its accessibility tree lazily, so the first read is sparse.
- **OCR reads, but can't act.** O7 found the text, yet only 0–12% of the targets, because buttons, sliders and icons have no text. It is useful for checking what's on screen, not for acting.
- **System state is cheap but slow to collect.** O1 is about 170 tokens. Collecting it takes 1.6 s, mostly a PowerShell call and the audio-device enumeration. The fast path doesn't use the full O1 snapshot; it calls the one API it needs.

These results set the agent's channels: **CDP interactive snapshot for the browser, UI Automation for native windows, and OCR and vision kept out of the action loop.**

## Measured latency

The command was spoken by Windows' synthetic voice into the real pipeline (STT → router → action → check against the real result). "End of speech → action" includes the 500 ms of silence the endpointer waits for. Latency target for simple commands: **1.5 s**.

| Task | Path | STT | Action | End of speech → action | Verified by |
|---|---|---:|---:|---:|---|
| D1 courses folder | fast | 340 ms | 84 ms | **925 ms** | An Explorer window titled Courses appears |
| D2 speaker 3% | fast | 349 ms | 1 ms | **850 ms** | The volume reads back as 3% |
| D3 VS Code project | fast | 351 ms | 69 ms | **921 ms** | A VS Code window shows the project |
| D4 lofi on YouTube | agent | 355 ms | 7.3 s | 8.2 s | The video is playing. 3 LLM calls, 6.7K tokens in / 72 out |
| D5 YouTube volume 50% | agent | 699 ms | 1.75 s | 2.95 s | The player reports volume 50. 2 LLM calls, 1.6K in / 46 out |
| D6 dictate | fast | 595 ms | 149 ms | **1,458 ms** | The test window holds exactly the dictated text |

**6/6 passed**, and every fast-path command came in under 1.5 s. Honest notes:

- STT is usually about 350 ms warm, a little over my 300 ms budget, and sometimes reaches 600–700 ms. D6 at 1,458 ms is the closest to the limit.
- Agent tasks are slow because of the round trips, not the model: 0.45–1.9 s per LLM call on gemini-3.5-flash-lite, plus page loads (about 2 s each for navigate and click). The agent says "On it" straight away so the wait isn't silent.
- On this free tier, `gemini-3.8-flash` timed out or returned 503 on every test call. It is last in the fallback chain, and failover moves on immediately instead of retrying.
- Bugs the eval caught: a focus trick that tapped Alt put apps into menu mode and ate the first letter ("dd retry logic…"), and Comet opened an extra onboarding window on every launch. Both are fixed.

## What works today, and what's next

**Works today (Windows 11):**
- the wake word, local GPU speech-to-text and the five fast-path intents;
- a browser agent over CDP on a separate Comet profile, plus UI Automation tools;
- a spoken safety gate and text redaction;
- the HUD, per-stage traces, the Perception Lab report and a D1–D6 eval.

**Roadmap** ([PLAN.md](PLAN.md)), each phase gated by evidence:
- the full Perception Lab (9 channels, 8 scenarios, comprehension grading by two LLMs) and a voice lab (STT bake-off on my recorded Hinglish, endpointing, TTS, echo cancellation, wake-word false triggers);
- your main browser profile via an extension, echo cancellation and barge-in, a custom wake word;
- a provider pool with quota tracking and a capped paid fallback;
- failure recovery, and vision only as a consented last resort;
- Ubuntu and macOS adapters.

## Setup and run

Needs Windows 11, Python 3.12, [conda](https://docs.conda.io/) and [uv](https://docs.astral.sh/uv/), plus [Comet](https://www.perplexity.ai/comet) or Chrome. An NVIDIA GPU is needed for local speech-to-text; without one, use `--stt groq` with a Groq key. A free [Gemini API key](https://aistudio.google.com/apikey) runs the agent.

```powershell
conda create -n vanta-submit python=3.12 -y
conda activate vanta-submit
# cuDNN 9 + cuBLAS 12 for GPU Whisper, inside the env only (~1 GB)
conda install -c conda-forge --override-channels "cudnn=9" libcublas "cuda-version=12" -y

cd submission
uv pip install -r requirements.lock --python "$env:CONDA_PREFIX\python.exe"
uv pip install --no-deps -r requirements-nodeps.txt --python "$env:CONDA_PREFIX\python.exe"   # openWakeWord without scipy/sklearn

# Whisper large-v3-turbo (~1.6 GB) into data/ (gitignored)
python -c "from faster_whisper import download_model; download_model('large-v3-turbo', output_dir='data/models/faster-whisper-large-v3-turbo')"

copy .env.example .env      # then put GEMINI_API_KEY (and optionally GROQ_API_KEY) in .env
# Edit config/aliases.yaml: your folders, audio device names and windows

python -m vanta_demo.doctor             # checks GPU/CUDA, Comet + DevTools port, API keys, OCR language
```

Run it:

```powershell
python -m vanta_demo.voice.listen --devices      # list microphones
python -m vanta_demo.voice.listen --mic 3        # say "Hey Jarvis", then a command
python -m vanta_demo.voice.listen --text "set speaker volume to 10%"   # no mic: text in, same pipeline

python -m vanta_demo.eval.demo                   # D1–D6 with pass/fail and per-stage latency
python -m vanta_demo.lab.setup youtube           # put a scenario on screen, then:
python -m vanta_demo.lab.run --all               # capture all channels, write data/report.html
python -m pytest -q
```

All captures, traces, the agent browser profile, models and the full report stay in `submission/data/`, which is gitignored. The full report contains your screen's text, so don't publish it.

Third-party models: openWakeWord's pre-trained models are CC BY-NC-SA 4.0 (non-commercial).

## How it was built with Claude

- **Spec:** I designed it with Claude in chat. It sets out the observation-channel question, the 15-task benchmark, the platform walls, and tonight's cut-down scope.
- **Build: Claude Code wrote everything here** inside a separate conda env, one milestone at a time:
  - the two plans, with provider limits and library facts checked against their docs;
  - the probes, the Perception Lab report and the voice pipeline;
  - the fast path, the CDP/UIA agent and the eval.
  
  I chose the channels from the lab's evidence and tested each milestone myself.
- **Run:** free-tier models: Gemini Flash-Lite for the agent, local faster-whisper for speech.
