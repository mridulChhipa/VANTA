# VANTA: Plan A, roadmap (Phases 0–3)

Approved 2026-12-07. Source of truth for goals: `docs/SPEC.md`. Tonight's submission build has its own plan in `submission/PLAN.md`.

Rules for both plans once coding starts: one milestone at a time, then stop and say what to run and what to look at. No image goes to any cloud API without your approval for that specific run. Keys live in `.env`, which is gitignored. Captured screen and voice data live under `data/`, also gitignored. Ask before anything over 200 MB or anything that stays resident. Every stage is timestamped, and nothing is optimised before it is measured.

**Environments (your instruction: nothing goes into the global Python).** Each plan gets its own conda env under `D:\envs\`, like your existing envs. Nothing is installed into `base` or the global Python.
- **Step 0, before M0.1 (you run it):** delete the old env with `! conda env remove -p D:\envs\vanta`. I haven't read what was in it, and nothing from it is reused.
- **Plan A:** recreate the env from scratch with `conda create -p D:\envs\vanta python=3.12`. Its contents come only from `environment.yml` and `requirements.lock`.
- **Plan B:** `conda create -p D:\envs\vanta-submit python=3.12`. It stays separate, so tonight's quick choices can't leak into the roadmap.
- **CUDA:** cuDNN 9 and cuBLAS for CUDA 12 come from conda-forge **inside the env** (`conda install -c conda-forge cudnn=9 libcublas cuda-version=12`). That replaces the Purfview DLL archive and any change to the global PATH; `conda activate` puts them on PATH for that env only. It is about 1 GB, so I ask before installing it (V0.2 and B3).
- **Python packages:** installed with `uv pip` targeting the env's own interpreter, never with a bare `pip`. They are pinned in `requirements.lock`, compiled from `pyproject.toml` with `uv pip compile`, and reproduced with `uv pip install -r requirements.lock --python D:\envs\<env>\python.exe`.
- **Commands:** every command below assumes `conda activate D:\envs\vanta` (or `vanta-submit` for Plan B). `uv run` is not used.


## 1. Goal, assumptions, verification

**Goal in my words:** build a voice layer that operates your Windows laptop for you. Its behaviour is designed from evidence: first measure, on your real screens, exactly what each observation channel would show an LLM, and at what token, latency and privacy cost. Then you pick the channel cascade per app family. Only after that does the agent loop get built, on free tiers plus a capped Sarvam fallback, behind a platform-adapter boundary so that Ubuntu and macOS can slot in later.

**Machine facts (checked read-only today):**
- Python 3.12.10 and uv 0.12.16.
- RTX 3050 6 GB Laptop GPU, driver 621.40, 0 MiB VRAM in use when checked.
- Comet 158.0.8127.333 at `%LOCALAPPDATA%\Perplexity\Comet\Application\comet.exe`.
- Windows 11 Home Single Language, build 26300.

Python 3.12 fits every candidate library's supported range.

**Verification results** (V = verified from an official source; A = assumption, checked in M0.1)

| # | Item | Finding | Status |
|---|---|---|---|
| 1a | Groq | gpt-oss-120b, gpt-oss-20b and qwen/qwen3.8-27b: 30 RPM, 1K RPD, 8K TPM, 200K TPD each. whisper-large-v3 and -turbo: 20 RPM, 2K RPD, 7.2K audio-sec/hour, 28.8K/day ([rate limits](https://console.groq.com/docs/rate-limits)). The page is ambiguous about whether this table is the Free plan or the Developer plan. | Numbers V; free-plan mapping **A**. Read `console.groq.com/settings/limits` |
| 1b | Groq data | "By default, Groq does not retain customer data for inference requests." Logs are kept up to 30 days for reliability or abuse. **ZDR is available to all customers** ([your data](https://console.groq.com/docs/your-data)). The page says nothing about training. | Retention V; no-training **A** |
| 1c | Gemini | Free-tier models: gemini-3.8-flash, 3.6-flash, 3-flash-preview, 3.5-flash-lite, 3.1-flash-lite, 2.5-flash-lite. Free-tier content is **used to improve Google's products** ([pricing](https://aistudio.google.com/docs/pricing)). Per-model free RPM and TPM are not published; they appear in AI Studio ([rate limits](https://aistudio.google.com/docs/rate-limits)). | Models and training V; limits **A** |
| 1d | Cerebras | No free tier. A $5 trial credit expires after 30 days and needs a card. gpt-oss-120b gets 5 RPM and 30K uncached TPM; qwen-3.8-27b gets 300 RPM ([limits](https://inference-docs.cerebras.ai/support/rate-limits)). | V. Speed benchmark only, if you want to add a card |
| 1e | OpenRouter | `:free` models: 20 RPM; 50 RPD, or 1,000 RPD after ≥10 credits purchased in total ([limits](https://openrouter.ai/docs/api/reference/limits)). Training depends on the upstream provider. | Limits V; training per model **A** |
| 1f | Sarvam prices | STT ₹0.49/min, billed per second. TTS Bulbul v4 Flash ₹2 per 1K characters, v3 ₹3. sarvam-105b ₹10 input / ₹0.25 cached / ₹25 output per 1M tokens. **Introductory pricing ends 31 Dec 2026, 24 days from now.** ₹100 credit on signup, credits never expire. HTTP 402 when credits run out. 60 RPM on 105B ([pricing](https://docs.sarvam.ai/api/getting-started/pricing)). | V |
| 1g | Sarvam API | OpenAI-compatible: `base_url=https://api.sarvam.ai/v1`, accepts `Authorization: Bearer`. sarvam-105b has 128K context. Sarvam-M has been removed ([chat completions](https://docs.sarvam.ai/api-reference/chat/chat-completions-v1.md), [migration guide](https://docs.sarvam.ai/api/migrations/from-gemini/chat-completion.md)). LiteLLM has a Sarvam provider ([docs](https://docs.litellm.ai/docs/providers/sarvam)). | V. Tool-calling quality and training policy **A** |
| 2a | Comet CDP | No official Comet doc. The Chrome rule since v136 is that the debugging port is ignored on the default profile ([Chrome blog](https://developer.chrome.com/blog/remote-debugging-port)). Community projects drive Comet with `--remote-debugging-port` ([comet-mcp](https://github.com/iconiczack93/comet-mcp)). Comet has `RemoteDebuggingAllowed` and `UserDataDir` policies ([Perplexity help](https://www.perplexity.ai/help-center/en/articles/13529668-comet-policies-and-controls)). Chrome 144+ can attach to a running browser through `chrome://inspect/#remote-debugging` plus an Allow dialog ([auto-connect](https://developer.chrome.com/docs/devtools/agents/use-cases/auto-connect)). | **A** for Comet. Tested in M0.1 |
| 2b | Comet unpacked ext | In the Chromium flow, unpacked extensions stay enabled only while Developer mode is on (Chrome 133+) ([PSA](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/cTdMVtxxooY)). `--load-extension` is being removed from branded builds ([RFC](https://groups.google.com/a/chromium.org/g/chromium-extensions/c/aEHdhDZ-V0E)). | **A** for Comet, including whether `comet://extensions` exists |
| 3 | UIA libraries | **uiautomation** 2.0.29 (Aug 2025): a wrapper over UIA COM, built on comtypes. Event handlers aren't documented. Its docs recommend running as admin, and say Electron needs `--force-renderer-accessibility` ([repo](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows)). **pywinauto** 0.6.9 stable (Jan 2025); classifiers stop at Python 3.7; 1.0.0b1 pre-release Oct 2026 ([PyPI](https://pypi.org/project/pywinauto/)). **comtypes** 1.5.0 (Nov 2026), Python ≥3.9 ([PyPI](https://pypi.org/project/comtypes/)). I found no published speed or event benchmark, so M0.3 measures them. | V. Speed claims **A** until measured |
| 4 | Voice Access and UAC | Not answered by Microsoft. The FAQ says Voice Access works at **sign-in** from 23H2, but doesn't mention UAC ([FAQ](https://support.microsoft.com/en-us/accessibility/windows/voice-access/voice-access-frequently-asked-questions-faqs)). UIA can't drive elevated or secure-desktop UI without trusted UIAccess ([MS policy](https://technet.microsoft.com/it-it/itpro/windows/keep-secure/user-account-control-allow-uiaccess-applications-to-prompt-for-elevation-without-using-the-secure-desktop)). | **A**. Manual test in M0.1 |
| 5a | faster-whisper | 1.2.1 (31 Oct 2025). Needs CUDA 12 cuBLAS and cuDNN 9. On Windows the NVIDIA DLLs come from Purfview's whisper-standalone-win archive. Ships Silero VAD v6 as ONNX ([PyPI](https://pypi.org/project/faster-whisper/), [releases](https://github.com/SYSTRAN/faster-whisper/releases)). | V |
| 5b | Silero VAD | 6.3 (23 Nov 2026). The pip package **requires torch**; ONNX via onnxruntime is supported. 8/16 kHz; under 1 ms per 30 ms chunk ([PyPI](https://pypi.org/project/silero-vad/)). Plan: load the ONNX file directly, no torch. | V |
| 5c | openWakeWord | 0.6.0 (**Feb 2024, stale**). onnxruntime only on Windows. Pre-trained: alexa, hey mycroft, hey jarvis, hey rhasspy. **Models are CC BY-NC-SA 4.0** ([PyPI](https://pypi.org/project/openwakeword/)). | V |
| 5d | Kokoro | `kokoro` 0.9.4 needs torch and the espeak-ng MSI, Python <3.13 ([PyPI](https://pypi.org/project/kokoro/)). **`kokoro-onnx` 0.6.1** (Aug 2026), Python 3.10–3.13, about 300 MB (80 MB quantised), has a GPU extra ([PyPI](https://pypi.org/project/kokoro-onnx/)). | V. kokoro-onnx on Windows **A** |
| 5e | Windows OCR | `winrt-Windows.Media.Ocr` 10.0.28000.2957 (31 Oct 2026), PyWinRT, Python ≥3.11 ([PyPI](https://pypi.org/project/winrt-Windows.Media.Ocr/)). Needs an installed OCR language (en-US). | Package V; language pack **A** |

**Other assumptions:**
- Build 26300 is an Insider-channel build, so Voice Access and UIA may differ from retail Windows.
- Home edition has no Group Policy editor, so policies are set through the registry.
- On Windows 11 24H2+, Wi-Fi scanning needs Location permission.
- OmniParser's icon detector is YOLO-based and probably AGPL-licensed. Check before using it.

## 2. Repo layout and the platform boundary

```
VANTA/
  PLAN.md  pyproject.toml  requirements.lock  environment.yml  .env.example  .gitignore   # .gitignore: .env, data/, *.wav
  # environment.yml: python=3.12 + conda-forge cudnn/libcublas only; everything else from requirements.lock
  docs/SPEC.md  docs/decisions/{verification,cascade,voice,providers}.md
  config/  aliases.yaml  sensitive.yaml  providers.yaml (limits, ₹ prices, caps, valid_until)
           scenarios/s1_youtube.yaml … s8_parrots.yaml  (setup steps + targets + questions)
           voice_prompts.yaml
  src/vanta/
    core/         observation.py  probe.py  prune.py  serialize.py  redact.py  tokens.py  trace.py  budget.py
    platform/     base.py         # Protocols: SystemState, WindowList, A11yTree, Ocr, ScreenCapture, Input, Audio, Credentials
                  __init__.py     # get_adapter() picks by sys.platform
                  windows/  system_state.py windows.py uia.py ocr.py capture.py input.py credentials.py dpi.py com.py
                  linux/    __init__.py  # stubs: raise NotImplementedError("Phase 5")
                  macos/    __init__.py  # stubs
    browser/      cdp.py  ext_bridge.py   # cross-platform; not under platform/
    extension/    manifest.json  sw.js  content.js   # MV3, platform-neutral
    lab/          probes/o1_system.py … o9_vision.py  runner.py  scenarios.py  labels.py  metrics.py  comprehension.py  report/
    voice/        record.py stt_bench.py endpoint_bench.py tts_bench.py aec_bench.py wake_bench.py   # Phase 0; runtime in Phase 1
    fastpath/  agent/  providers/  hud/   # Phases 1–2
  tests/
  data/           # gitignored: captures/, voice/, traces/, reports/, agent-profile/, models/
  submission/     # Plan B, its own conda env (vanta-submit)
```

Rule: `core/` and `lab/` import only `platform.base` protocols, never `platform.windows`. A CI-style test (`tests/test_boundary.py`) greps imports to enforce it.

## 3. Probe interface and Observation record

```python
class Probe(Protocol):
    channel: str                              # "O3"
    def available(self) -> Availability       # ok / missing dep / needs setup, with reason
    def capture(self, ctx: CaptureCtx) -> Raw # the only timed OS/browser work -> capture_ms
    def to_elements(self, raw: Raw) -> list[Element]
    variants: list[Variant]                   # (prune rules, serializer, caps)

# runner: capture once -> for each variant: prune -> redact(elements) -> serialize -> redact(text) -> count tokens -> Observation
```

```
Observation {
  channel, variant, scenario, run_id, captured_at, platform,
  context: {window_title, process, monitor, dpi_scale},
  timing: {capture_ms, serialize_ms, cold: bool},
  tokens: {o200k, qwen},                     # CHANGED: the pool rotates models, so count with each tokenizer family
  counts: {raw_elements, pruned_elements},   # ADDED: shows what pruning throws away
  elements: [{ref, role, name, value, states, actions, bbox?, native?}],
  llm_text,
  redactions: [{kind, ref, reason}],         # kind and count only; never the secret itself
  privacy: {contains_image, sensitive_app, sent_to: []},   # ADDED: audit trail for "0 unapproved images"
  errors
}
```

Why the changes:
- `variant` turns one capture into many comparable records.
- `ref` is a short ID the LLM sees (`e12`). `native` (UIA RuntimeId, CDP backendNodeId) is never serialized. It is what makes an ID actionable, and stable across steps.
- `bbox` is in physical pixels plus `dpi_scale`, so coordinates mean the same thing on every monitor.
- Tokens: gpt-oss uses o200k (tiktoken); Qwen uses its `tokenizer.json`. Gemini is estimated from o200k with a ratio calibrated once via its countTokens call.

## 4. Probes O1–O9

Each probe lists its library, what it captures, the variants to compare, redaction, known pitfalls, and how we check it worked. Each one also says what the LLM sees, what it misses, and how that changes the agent's decisions.

### O1: System state
- **Library:** pycaw (Core Audio, a volume per endpoint); `winrt-Windows.Devices.WiFi`, `.Radios` and `.Bluetooth`; `netsh wlan show networks mode=bssid` as a cross-check; psutil for battery; WMI `WmiMonitorBrightness` for brightness; `Get-StartApps` for installed apps.
- **Captures:** a small JSON of devices, levels, networks, signal strength and saved profiles, paired BT devices, battery, brightness, and apps.
- **Variants:** full JSON or compact `key=value` lines; with or without the app list (about 200 entries, which dominates the token count).
- **Redaction:** drop BSSIDs and MAC addresses. Device names may hold your name; mask them if you want.
- **Pitfalls:**
  - CoInitialize per thread for pycaw.
  - netsh output is localised.
  - The Wi-Fi scan is empty without Location permission (24H2+).
  - WinRT async calls need an event loop.
- **Check:** values match the Settings app, and a volume read follows a manual change.
- **What it does to the agent:** it shows exact device state with names that map straight onto A2 calls. It shows nothing about app content. With O1 the agent never needs to "look" to change a setting, so tasks 7, 8, 10 and 13 become fast-path tasks with no LLM.

### O2: Window list
- **Library:** pywin32 `EnumWindows`, `GetWindowThreadProcessId`, `DwmGetWindowAttribute(CLOAKED)`, `MonitorFromWindow`, `GetDpiForWindow`; psutil.
- **Captures:** top-level windows: title, process, focus, z-order, monitor, minimised, and an elevated flag.
- **Variants:** Alt-Tab-visible only or all windows; with or without the exe path.
- **Redaction:** titles of windows from sensitive apps are replaced by the app name.
- **Pitfalls:**
  - Cloaked windows (UWP apps, other virtual desktops).
  - UWP Settings is hosted in `ApplicationFrameHost`; resolve the child window to find the real process.
  - Elevated windows are listed but **can't be driven (UIPI)**. Flag them.
- **Check:** the list matches Alt-Tab.
- **What it does to the agent:** it costs about 100 tokens and answers "which window?". It hides everything inside the windows. It is enough for task 11 without any tree.

### O3: UI Automation tree (focused window)
- **Library:** raw **comtypes** `IUIAutomation` with a **CacheRequest** (TreeScope_Subtree; ControlType, Name, Value, AutomationId, IsEnabled, IsOffscreen, HasKeyboardFocus, IsPassword, BoundingRectangle, `Is*PatternAvailable`). That returns the subtree in one cross-process call. Baseline: the `uiautomation` library's walker. pywinauto is not benchmarked; its stable release predates Python 3.8 support.
- **Variants:**
  - Scope: full, interactive-only, visible-only, focused-window-only.
  - Depth: 8, 12 or ∞. Name truncation: 40, 80 or ∞.
  - Format: indented outline, JSON, or a compact `e12 button "Play" [invoke]` line.
  - Pruning rules: collapse unnamed single-child panes; drop unnamed non-interactive leaves; fold text children into the parent's name.
- **Redaction:** IsPassword → value `‹masked›`. A sensitive process → skip the subtree. Regex pass on the text.
- **Pitfalls:**
  - Run UIA on its own **MTA worker thread**. UIA calls from the future tkinter STA thread can deadlock on our own windows.
  - Call `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)` at startup, or every bbox is scaled wrongly.
  - Chromium and Electron turn on accessibility lazily, so the **first** query returns a sparse tree. Measure cold and warm separately. VS Code may need `editor.accessibilitySupport: on`.
  - Virtualised lists (Explorer) expose only realised items.
  - Set `ConnectionTimeout` and `TransactionTimeout` for hung apps.
  - We stay **unelevated**, against uiautomation's admin advice. Elevated windows come back empty, and we record that as evidence.
- **Check:** target recall against labels. Each `ref` resolves back via RuntimeId to an element whose pattern is available, as a dry run with no click.
- **What it does to the agent:** it shows roles, names, states and actions for native apps. Custom-drawn UI and canvas content are invisible, and raw trees are huge. The agent can act on meaning (Invoke/Value), but only within the token budget that pruning buys.

### O4: Browser, main profile (two flavours, both probed)
- **O4a, MV3 extension:**
  - A content script builds an accessibility-style snapshot: interactive and visible elements, role (ARIA or implicit), accessible name, and value.
  - Plus `chrome.tabs` (the tab list, which tab is audible) and media elements (`paused`, `volume`, `currentTime`).
  - The bridge is a **WebSocket on 127.0.0.1 with a per-install token**. It avoids the native-messaging registry path, which is unknown for Comet.
  - Optional: `chrome.debugger` for the full AX tree. It shows an "is debugging" infobar.
- **O4b, auto-connect:** `comet://inspect/#remote-debugging` → Allow → CDP on the main profile. It reuses the O5 serializers.
- **Variants:** the same set as O5, plus the tab list with or without URLs.
- **Redaction:**
  - `input[type=password]` and `autocomplete=cc-*` are masked in the page.
  - `sensitive.yaml` domains (bank, mail) are never serialized.
  - URLs lose their query strings.
- **Pitfalls:**
  - The MV3 service worker sleeps; an open WebSocket keeps it alive.
  - Cross-origin iframes need `all_frames`. Shadow DOM needs a recursive walk.
  - Developer mode must stay on.
  - O4b's Allow dialog has to be clicked, by Voice Access or by you. While it is enabled, **any local process can attach to your logged-in profile** ([cookie-theft write-up](https://specterops.io/blog/2026/08/13/chrome-devtools-protocol-cookie-theft/)).
- **Check:** the tab list and the playing video's volume match what you see.
- **What it does to the agent:** it can see your real, signed-in tabs (Amazon cart, PDFs). Pages are visible only where the extension runs or the session is allowed. **You decide after M0.7:** which O4 flavour Phase 2 uses.

### O5: CDP, agent profile
- **Library:** Comet launched with `--remote-debugging-port=9222 --user-data-dir=data/agent-profile`, bound to 127.0.0.1. Two clients are compared:
  - raw CDP over `websockets`: `Accessibility.getFullAXTree`, `DOMSnapshot.captureSnapshot`, `Runtime.evaluate`;
  - Playwright `connect_over_cdp` plus `aria_snapshot()`, with no bundled browsers downloaded.
- **Variants:** Playwright's ARIA YAML, a pruned AX outline, or an interactive-only DOM list with refs; viewport-only or the full page.
- **Redaction:** as O4.
- **Pitfalls:**
  - Out-of-process iframes need `Target.setAutoAttach`.
  - Call `Accessibility.enable` first.
  - YouTube's volume control is a custom slider; check `aria-valuenow`.
  - The port refuses to open if a Comet instance is already running on that profile.
- **Check:** recall on the YouTube targets. `backendNodeId` stays stable across two captures.
- **What it does to the agent:** it shows everything the page holds, including JS state (`video.volume`). This profile has no sign-ins. It is the strongest web channel for tasks 5 and 9, and needs no extension.

### O6: Web through the OS tree
- **Library:** the O3 probe, scoped to Comet's `Chrome_RenderWidgetHostHWND` document.
- **Pitfalls:**
  - Asking UIA for the tree **turns on Chromium's full accessibility mode**. Measure Comet's RSS and CPU before and after, and check whether the mode stays on.
  - The cold read is slow.
- **Check:** compare recall against O5 on the same page.
- **What it does to the agent:** it is the only **zero-install** route into your main profile. It shows less detail and is slower, and media state is visible only through slider values. It is a fallback when O4 isn't available.

### O7: Local OCR of a region
- **Library:** capture with `mss` (BitBlt), or `PrintWindow(PW_RENDERFULLCONTENT)` for occluded windows. OCR with Windows.Media.Ocr through PyWinRT (`SoftwareBitmap` → `OcrEngine.TryCreateFromUserProfileLanguages`).
- **Variants:** lines or words; with bboxes snapped to a 10 px grid, or without; grouped into reading-order blocks or not.
- **Redaction:**
  - Password-field boxes from O3 are blacked out **before** OCR.
  - Regex pass: email, +91 phone, Luhn-valid card numbers, OTP near "OTP/code", API-key prefixes (`gsk_`, `sk-`, `AIza`), Aadhaar (Verhoeff check), PAN.
- **Pitfalls:**
  - The DPI-awareness mismatch crops the wrong region.
  - DRM video renders black.
  - Check `OcrEngine.MaxImageDimension` and tile large images.
  - The en-US OCR language must be installed.
- **Check:** recall on the visible-text targets.
- **What it does to the agent:** it shows text exactly as rendered, in any app. It gives no roles, no states and no icons. The agent can read, but must click by coordinates (A6), so it fits verification and reading tasks, not action.

### O8: Local element detection (ONNX)
- **Library:** an OmniParser-style YOLO icon detector exported to ONNX, run on onnxruntime-gpu. It shares the CUDA 12 / cuDNN 9 DLLs with faster-whisper. There is no caption model. Each box is named from the OCR text inside it and from UIA `ElementFromPoint`.
- **Variants:** confidence threshold 0.3 or 0.5; boxes plus derived names, or boxes only.
- **Pitfalls:** VRAM shared with STT; letterbox scaling; DPI. **Licence check** (likely AGPL). The download needs your OK.
- **Check:** recall on icon-only targets, such as the YouTube settings gear, against O3 and O5.
- **What it does to the agent:** it finds clickable things in custom-drawn UI. Labels are weak and actions are coordinates only. It is the step just before vision, in Phase 3.

### O9: Screenshot to a cloud vision model
- **Lab default is prepare-only.** Crop the focused window or a target region, downscale to a 1024 px long side, encode as JPEG q80, and write `image.jpg`. `llm.txt` gets `[image 1024×640 ≈ N tokens]`.
- **Sending** happens only with `--send-image`, a typed per-run confirmation, and a log in `privacy.sent_to`.
- **Redaction:** blur password and sensitive-app regions before encoding.
- **Check:** the image never leaves `data/` without an entry in the approval log.
- **What it does to the agent:** it shows everything, including looks (tasks 3 and 4). It costs tokens, privacy and rate limit. It is the last resort and needs consent.

## 5. Scenarios and hand-labelled targets

Each `config/scenarios/sN_*.yaml` holds four things:
- **setup steps**, scripted where possible (`vanta lab setup sN`);
- **targets**, each a role plus a name regex, so they match across channels;
- **3–4 comprehension questions** with expected answers;
- a **sensitive flag**. Sensitive scenarios go to Groq only, never Gemini.

| # | Setup | Targets (hand-labelled) |
|---|---|---|
| S1 | Agent-profile Comet: YouTube video playing plus 2 other tabs | video title; play/pause; mute; volume slider (and its value); current time; progress bar; settings gear; YouTube tab entry; other tab titles |
| S2 | Amazon search for "trimmer", then a product page | search box; first 3 result titles, prices and ratings; product title; price; variant selector; quantity; Add to Cart |
| S3 | Spotify web, search "Na Na Na Akon" | search box; top result title and artist; its play button; first 3 track rows with play buttons; player play/pause |
| S4 | `explorer shell:Personal` (Documents) | address/path; first 10 item names; New; Sort; View; search box; nav pane "Documents" |
| S5 | `code <test project>`, then Ctrl+` | explorer tree items; active editor tab; terminal input; panel toggle; Source Control; status-bar branch. Sensitive by default |
| S6 | `ms-settings:network-wifi`, then Win+A | Wi-Fi toggle; connected SSID; "Show available networks"; "Manage known networks"; QS Wi-Fi, Bluetooth, volume and brightness |
| S7 | A local public PDF opened in Comet | first paragraph text; page n/N; zoom; find; download |
| S8 | `lab/fixtures/parrots.html` with two local images | both image elements (alt text, left/right); page title |

Scenarios S2, S3 and S7 are captured in both profiles: agent (O5) and main (O4a, O4b, O6). Parrot images are downloaded once from Wikimedia Commons into `data/`.

## 6. Metrics and the comparison report

- **Per channel × variant × scenario:**
  - tokens (o200k and qwen);
  - capture_ms p50/p95, cold (first read after focusing the app or restarting Comet) and warm (n=20);
  - serialize_ms;
  - raw and pruned element counts;
  - **actionable share**: pruned elements with at least one action, divided by all pruned elements;
  - **target recall**;
  - **comprehension score**;
  - redaction hits;
  - probe RSS and target-app RSS change (O6).
- **Comprehension:** one call per `llm.txt`, answering all of that scenario's questions as JSON. The grader checks text answers against the expected answer by containment, and maps ID answers (`"e12"`) back to the element to check it is the target. The primary grader is Groq gpt-oss-120b with ZDR on. Gemini Flash-Lite runs as a second grader on non-sensitive scenarios only, to show whether the score depends on the grader.
- **Quota:** 8 scenarios × 10 channel-flavours × the top 2 variants ≈ 160 calls of about 2.5K tokens ≈ 400K tokens. Groq gives 200K a day per model, so grading spans about 2 days. The runner resumes from where it stopped.
- **Report:** `vanta lab report` writes the self-contained `data/reports/<run>/index.html`, with no CDN, kept local, and never published. For each scenario it shows:
  - a metrics table, with the best value in each column highlighted;
  - side-by-side `<pre>` columns of every channel's `llm.txt` (variant dropdown, synced scrolling, target hits highlighted);
  - a channel × scenario heatmap for the metric you pick.

## 7. Voice lab (runs alongside the probes)

- **V1 Record.** `vanta voice record` prompts about 60 utterances from `voice_prompts.yaml`: all 15 tasks phrased several ways, half Hinglish (for example, "courses wala folder kholo"). Each is labelled with transcript, intent and slots. You record each once on the laptop mic and once on the headset, for about 120 WAVs at 16 kHz. Separately:
  - 20 utterances with mid-sentence pauses, for endpointing;
  - 60 minutes of normal talk, with YouTube playing, for wake-word false triggers.
- **V2 STT bake-off:**
  - Candidates: faster-whisper large-v3-turbo, distil-large-v3.5, small and medium (int8_float16 on the GPU); language auto, `en` or `hi`; an `initial_prompt` with your aliases. Then Groq whisper-large-v3-turbo, and Sarvam STT (about 6 min of audio, about ₹3).
  - IndicConformer is **excluded** under the ONNX-only rule unless an ONNX export turns up.
  - Metrics: WER after normalisation (Devanagari transliterated to Latin, lowercase, numbers as digits); **slot preservation** (does "3", "courses" or "scrapers" survive?); warm latency; real-time factor; peak VRAM (pynvml); ₹ per minute.
- **V3 Endpointing.** Run offline over the pause set: fixed silence of 300, 500, 700 or 900 ms, against a semantic check (silence of 250 ms or more AND a streaming partial with the intent's slots filled). Score the cut-off rate and the delay added after you actually stop.
- **V4 TTS.** kokoro-onnx on GPU and on CPU, Piper (ONNX), and SAPI through pyttsx3. Measure time to first audio, sentence-streamed. Also real-time factor and VRAM, plus your 1–5 naturalness rating on 10 sentences with Indian names.
- **V5 Echo cancellation.** TTS plays on the laptop speakers while we record the mic and a WASAPI loopback reference. Candidates: a WebRTC APM Python binding, speexdsp, and Windows communications-mode AEC (each **A** until installed). Metrics: echo suppression in dB, VAD and wake false triggers during TTS, and barge-in detection when you talk over it.
- **V6 Wake word.** openWakeWord pre-trained models: false triggers per hour on the 60-minute recording, misses over 50 tries per mic, and idle CPU over 10 minutes with VAD gating (target ≤ 3%). Licence: the models are non-commercial.

## 8. Milestones

Each milestone is about a day of work or less, and ends with a command to run and an output to look at.

**Phase 0: Perception and Voice Lab.** Gate: matrix filled in, voice results in, and your cascade per app family written in `docs/decisions/cascade.md`.

| ID | Work | You run → you inspect |
|---|---|---|
| M0.1 | Once you've removed the old env, create a fresh `D:\envs\vanta` (Python 3.12 only; no CUDA yet). Skeleton, `git init` (asking you first), `.env.example`. Doctor also confirms `sys.prefix` is `D:\envs\vanta`. Doctor: CUDA DLL load, VRAM, Comet version, CDP with a temp profile, CDP ignored on the default profile (you close Comet), key pings with no screen data, OCR languages, DPI. Guided manual checks: `comet://inspect/#remote-debugging`, `comet://extensions`, **Voice Access on a UAC prompt** | `conda activate D:\envs\vanta`, then `vanta doctor` → `data/doctor.json` plus `docs/decisions/verification.md`, with every **A** in §1 turned into pass or fail |
| M0.2 | Lab core: Observation, Probe, runner, tokens, redaction, scenario registry; O1 and O2 | `vanta lab capture S4 --ch O1,O2` → `data/captures/…/llm.txt`; `pytest` |
| M0.3 | O3 comtypes cached probe, the uiautomation baseline, all variants | `vanta lab bench O3 --scenarios S4,S5,S6 -n 20` → p50/p95 table plus llm.txt per variant |
| M0.4 | Scenario setup scripts, targets, questions; recall matcher | `vanta lab setup S1` then `vanta lab recall S4` → recall per channel |
| M0.5 | O5 (raw CDP vs Playwright) and O6, with Comet RSS before and after | `vanta lab capture S1 --ch O5,O6` → llm.txt, `comet_rss_delta` |
| M0.6 | O4a MV3 extension plus WebSocket bridge | Load it unpacked in Comet; `vanta lab capture S1 --ch O4a` → tab list and video volume |
| M0.7 | O4b auto-connect; written comparison of O4a and O4b | `vanta lab capture S7 --ch O4a,O4b` → **you pick an O4 flavour** |
| M0.8 | O7 OCR plus capture; O9 prepare-only | `vanta lab capture S7 --ch O7,O9` → OCR llm.txt and `image.jpg` (not sent) |
| M0.9 | O8 ONNX detector (**ask before download**, licence check) | `vanta lab capture S1 --ch O8` → boxes overlaid on `overlay.png` |
| M0.10 | Comprehension runner, quota throttle, resume | `vanta lab grade --scenarios S4` → score and the raw grader answers |
| M0.11 | Full matrix run and HTML report | `vanta lab run-all`, then `vanta lab report` → open `index.html` |
| V0.1 | Recorder and prompt list (about 1 hour of your time) | `vanta voice record --mic laptop` → WAVs and labels |
| V0.2 | STT bake-off (**ask before** the CUDA DLLs and model downloads) | `vanta voice stt-bench` → WER, slot and latency table |
| V0.3 | Endpointing simulation | `vanta voice endpoint-bench` → cut-off rate vs added delay |
| V0.4 | TTS and AEC bench | `vanta voice tts-bench` and `aec-bench` → TTFA and dB table, A/B WAVs |
| V0.5 | Wake word and idle CPU | `vanta voice wake-bench` → false triggers per hour, misses, CPU% |
| G0 | Gate review. I summarise; **you write** the cascade and voice choices | `vanta lab report` and `vanta voice report` |

**Phase 1: Voice fast path.** Gate: tasks 1, 7, 8, 10, 11, 13 and 15 pass; simple commands ≤ 1.5 s p95; intent accuracy ≥ 95% on your recordings.

| ID | Work | Run → inspect |
|---|---|---|
| M1.1 | Audio daemon: capture → AEC → wake → VAD → endpointing; idle CPU meter | `vanta listen --debug` → timestamped events, CPU% |
| M1.2 | STT plus tracer (JSONL traces) | `vanta listen` → transcript with per-stage ms |
| M1.3 | Router: rules plus a small ONNX embedding classifier (ask) | `vanta eval intents` → accuracy and confusion matrix |
| M1.4 | Executors for tasks 1, 7, 8 and 15; aliases (asks the first time); verification | `vanta say "set speaker volume to 3%"`, then by voice |
| M1.5 | Task 11 (unsaved-changes prompt read aloud via UIA) and task 10 (Wi-Fi, fully local) | `vanta say "switch wifi"` → network changes, internet reachable |
| M1.6 | Task 13. Connecting a paired headset has no simple public API. **You decide:** `BluetoothSetServiceState`, or UIA on the Settings page | `vanta say "connect my headset"` |
| M1.7 | Speech out: streaming, barge-in, "stop" | Speak over it → it stops within 300 ms (trace) |
| M1.8 | tkinter HUD; Phase 1 eval | `vanta eval phase1 --repeat 5` → pass table and p95 |

**Phase 2: Agent loop.** Gate: ≥ 70% of the 15 tasks pass; median observation ≤ 1,500 tokens; 0 unapproved images.

| ID | Work | Run → inspect |
|---|---|---|
| M2.1 | Provider pool (§9); a mock 429 server; LiteLLM vs custom measured → **you decide** | `vanta providers status` and `pytest tests/providers` |
| M2.2 | Observation manager: cascade from G0, budget, redaction, stable refs | `vanta observe` → what the agent would see now, with tokens |
| M2.3 | O10 UIA events → diffs, debounced | `vanta observe --watch` → diffs as you click around |
| M2.4 | Action executor A1–A5, verification, tool schemas | `vanta act --dry-run` |
| M2.5 | Safety gate; Credential Manager via `keyring`; secrets never reach the LLM | `pytest tests/safety`; spoken confirmation demo |
| M2.6 | Agent loop with parallel narration; tasks 2, 5, 9, 12 | `vanta eval tasks 2,5,9,12` |
| M2.7 | Main-profile channel (your O4 pick); tasks 6 and 14 | `vanta eval tasks 6,14` |
| M2.8 | Full eval harness | `vanta eval all --repeat 3` → pass rate, median tokens, image audit |

**Phase 3: Recovery and vision.** Gate: tasks 3 and 4 pass; every injected failure ends in a spoken explanation.

| ID | Work | Run → inspect |
|---|---|---|
| M3.1 | Failure taxonomy and injector (missing element, no-op action, 429 storm, network drop, garbage STT) | `vanta eval inject --list` |
| M3.2 | Recovery ladder: ask by voice → ask for vision → vision (redacted crop) | `vanta eval inject element_missing` → trace plus spoken log |
| M3.3 | O7 and O8 in the cascade before vision | Recall of the pre-vision steps in the trace |
| M3.4 | Tasks 3 and 4 | `vanta eval phase3 --inject all` |

## 9. Provider pool

- **Quota tracking:**
  - A token bucket per (provider, model) for RPM, TPM, RPD and TPD.
  - Groq refills from its `x-ratelimit-*` response headers.
  - Gemini and OpenRouter use local counting plus 429 RetryInfo (header support is **A**).
  - Requests are estimated with the tokenizer before sending. State is persisted in `data/pool.sqlite`, so daily counts survive restarts.
- **Routing:** the SPEC's 8 rules, plus each observation's privacy class:
  - `sensitive_app` → Groq and Sarvam only;
  - Gemini free and unknown OpenRouter upstreams are excluded for sensitive content;
  - one model sticks for the whole task, and failover on 429 or 5xx is immediate.
- **Sarvam caps:**
  - `providers.yaml` holds the ₹ prices and a `valid_until: 2026-12-31`. After that date the router refuses Sarvam LLM calls until you confirm the new prices.
  - Default caps: ₹50 a month (SPEC) and ₹5 a day. Every call is logged to a ledger.
  - A spoken warning at 80%, a hard stop at 100%, and a 402 response disables Sarvam.
- **LiteLLM Router vs custom:**

  | | LiteLLM Router | Custom (about 300 lines on the `openai` SDK) |
  |---|---|---|
  | Providers | Groq, Gemini, OpenRouter and Sarvam built in | All four speak OpenAI-style chat; one base_url each |
  | Limits, failover | rpm/tpm per deployment, cooldowns, fallbacks | Our buckets, read from the headers |
  | Privacy, ₹ caps | Custom hooks needed anyway | Native |
  | Cost | Large dependency tree; import time and RAM count against the 1.5 GB budget | Minimal |

  **Recommendation:** custom. M2.1 measures LiteLLM's import time, RSS and failover latency, and you decide from those numbers.

## 10. Risks and questions

**Risks:**
1. Groq free-plan limits may be below the published table; M0.1 reads the real ones.
2. Sarvam intro pricing ends in 24 days.
3. Comet may diverge from Chrome on CDP and extensions.
4. Voice Access may fail on UAC, which breaks the voice-only setup story.
5. openWakeWord is stale and its models are non-commercial.
6. Chromium's accessibility activation slows Comet down.
7. Bluetooth connect has no clean API.
8. Insider build 26300 behaviour.
9. Echo cancellation on laptop speakers may simply fail; the fallback is a headset.

**Questions for you (answer at the milestone named):**
1. M0.1: may I `git init` here? Should the public submission repo be **only** `submission/`, or the whole VANTA repo, which includes SPEC and PLAN?
2. M0.4: which apps and sites are sensitive (`sensitive.yaml`)? Is S5 sensitive?
3. V0.1: your wake word; pre-trained options only until a custom one exists.
4. M2.1: your Sarvam daily and monthly caps, if not ₹5 a day and ₹50 a month.
5. M3.2: do visual-by-nature requests count as approval for vision? This is a SPEC open question.

## Verification (both plans)

- **Every milestone:** its command above runs, plus `pytest`. Unit tests cover redaction (seeded secrets must never appear in llm.txt), token counts, the import-boundary test, provider failover against a mock 429, and Sarvam cap enforcement.
- **Image audit:** `vanta audit images` lists every image that left the machine, with its approval. It must be empty unless you approved a run.
- **Phase gates:** scored only from `vanta eval …` output on the SPEC's 15-task table.
