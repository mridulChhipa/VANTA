# Voice OS Agent: Spec v0.1

Dec 7, 2026 · @Mridul

## Summary and goals

The agent is a hands-free voice layer over the whole desktop: after login you speak and it acts, with no keyboard, mouse or touchpad. It ships on Windows first, the only machine available now, then on Ubuntu and macOS. Simple commands act within 1.5 s of you finishing speaking, on free model tiers plus a small, capped spend from your existing Sarvam AI credits.

The build does not start with an agent. It starts with a **Perception Lab** that shows, channel by channel, exactly what the LLM would see on your real screens. You then choose the observation and action channels from measured evidence, not from intuition.

**Goals**

1. **Evidence before architecture.** Every observation channel gets a measured profile on your real apps: what it exposes, token cost, capture latency, coverage, and whether its elements can be acted on.
2. **Fast.** Simple commands run without an LLM. Multi-step tasks start talking within a second, and speech never blocks an action.
3. **Lean context.** Observations are pruned text. Images go to a cloud model only after your spoken approval.
4. **Portable.** One core with platform adapters, so Ubuntu and macOS slot in later without a rewrite.

**Success metrics** (proposed targets; Phase 0 evidence may revise them)

| Metric | Prototype | Full app |
| --- | --- | --- |
| Eval-suite pass rate | ≥ 70% | ≥ 90% |
| Simple command: end of speech → action, p95 | ≤ 1.5 s | ≤ 1.0 s |
| Multi-step task: end of speech → first spoken words | ≤ 1.0 s | ≤ 0.7 s |
| Median tokens per observation sent to the LLM | ≤ 1,500 | ≤ 1,000 |
| Images sent to a cloud model without approval | 0 | 0 |
| Agent footprint: resident RAM / GPU VRAM | ≤ 1.5 GB / ≤ 3 GB | ≤ 1 GB / ≤ 3 GB |
| CPU while idle and listening | ≤ 3% | ≤ 2% |
| Model spend | ₹0 new; Sarvam within cap | ₹0 new; Sarvam within cap |

## Today's submission build

A cut-down Windows demo ships tonight for the [Claude Student Builds form](https://docs.google.com/forms/d/e/1FAIpQLSf0JtAAQY-u4NNLckgI_L1mO_vxWTYvpq9iA1hQNwI47tL6Ww/viewform): voice in, six real tasks done hands-free, and a Perception Lab report that shows what the agent sees. The rest of this spec stays the roadmap.

The form publishes no judging criteria or deadline. Anthropic's Student Programs team reads it, and builds may be reposted on Anthropic's social accounts. So the build optimises for two things: a demo that is clear in 30 seconds, and a repo that runs.

**What the form needs**

| Form field | What to submit |
| --- | --- |
| Build title | Short and concrete; name what it does, not the tech |
| Category | Productivity |
| How you built it (required) | 3–4 sentences: Claude helped design this spec, Claude Code built the probes, voice pipeline and agent, and free-tier models run it |
| Claude products used (required) | Tick only what you actually used: Claude Code and Claude.ai chat; Claude Docs goes under "other features" |
| Repo link (required) | Public GitHub repo with the README below |
| Demo video (optional) | Your strongest asset: 2–3 minutes, hands visibly off the keyboard |
| Suggestions for Anthropic (required) | Your own honest friction points, or N/A |

**In scope today**

- Windows only. Comet is driven over the DevTools Protocol with a separate agent profile. If Comet won't open a debugging port within 20 minutes, use Chrome with a separate profile for today.
- Wake word: one of openWakeWord's pre-trained models. A custom word comes later.
- STT: faster-whisper on the GPU. If CUDA setup takes more than 30 minutes, use Groq's hosted Whisper for today.
- TTS: Windows' built-in voice through pyttsx3. The mic is muted while it speaks, so no echo cancellation or barge-in today.
- Fast path with five intents: open a folder by alias, set a device's volume, open a recent VS Code project, switch window, dictate text.
- Agent path: a Groq tool loop with Gemini as fallback. Tools over CDP (snapshot, navigate, click, type, control media) and UI Automation (snapshot the focused window, invoke).
- Perception Lab, mini: probes O1, O3, O5 and O7 on three scenarios, in one HTML report.
- HUD: a small always-on-top window showing transcript, route, per-stage latency and tokens.

**Moved to the roadmap:** the main-profile extension, Sarvam routing, a custom wake word, echo cancellation and barge-in, vision escalation, Ubuntu and macOS, voice-guided setup, and the Spotify and Amazon tasks (they need sign-ins in the agent profile; stretch only).

**Demo tasks that must work on camera**

| # | You say | Path | What it shows |
| --- | --- | --- | --- |
| D1 | "Open my courses folder" | Fast | Personal aliases; action in about a second |
| D2 | "Set speaker volume to 3%" | Fast | A direct OS call, no LLM |
| D3 | "Open VS Code with the scrapers project" | Fast | Reads VS Code's recent workspaces |
| D4 | "Play lofi music on YouTube in Comet" | Agent | Browser tools over CDP |
| D5 | "Set the YouTube volume to 50%" | Agent | Acts inside the page, not the Windows mixer |
| D6 | "Type this into Claude Code: add retry logic to the scraper" | Fast | Dictating a prompt to the tool that built the agent |

Stretch, only if time is left: "Summarise this page" (agent reads the page and speaks a summary).

**Done tonight means**

- [ ] D1–D6 succeed end to end, by voice only, on camera.
- [ ] The HUD shows simple commands under 1.5 s from end of speech.
- [ ] Perception Lab report for three scenarios, with tokens and latency per channel.
- [ ] Public repo with README, setup steps and the report screenshot.
- [ ] Demo video uploaded and form submitted.

**Time plan, today (IST)**

1. 15:45–16:15 Setup: repo, Python environment, Groq and Gemini keys, check that Comet opens a CDP port with a separate profile.
2. 16:15–17:45 Perception Lab mini: probes O1, O3, O5, O7 and the HTML report.
3. 17:45–19:30 Voice fast path: wake word, VAD, STT, router, five intents, TTS, and the HUD.
4. 19:30–20:00 Break and buffer.
5. 20:00–21:45 Agent path: Groq tool loop with Gemini fallback; D4 and D5.
6. 21:45–22:30 Repo polish: README, architecture diagram, latency table, report screenshot.
7. 22:30–23:15 Record and upload the demo video.
8. 23:15–23:45 Fill in and submit the form.

If a block overruns by 30 minutes, drop its stretch items and move on. The video and form slots don't move.

**What should make it stand out**

- **Open on the result.** Hands off the keyboard, one spoken command, the laptop acts, and the HUD shows the measured latency. Setup comes later in the video, if at all.
- **Show what the agent sees.** One screen through four channels side by side (UI tree, browser snapshot, OCR text, system state) with token counts. Few agent projects show their observation space.
- **Real numbers, honestly labelled.** Measured latency and pass rate, including what failed.
- **Close the Claude loop.** D6 dictates a prompt into Claude Code, the tool that built the agent.
- **One line on why it matters.** Hands-free control helps people who can't easily use a keyboard or mouse. Say it's a prototype; don't overclaim.

**README outline:** pitch and demo link → the observation-space idea → architecture diagram → Perception Lab results → measured latency → what works today and the roadmap → setup and run → how it was built with Claude.

**Claude Code prompt for today's build** (paste after saving this doc as `docs/SPEC.md`; the longer kickoff prompt at the end of this doc is for the roadmap)

```markdown
Read docs/SPEC.md, especially "Today's submission build". We are building that cut-down prototype today on Windows 11 and submitting it tonight. The rest of the spec is the roadmap; do not build it.

## How to work
- Spend at most 10 minutes on a plan, then build in the order below. Each step ends with a command I can run; stop and tell me what to run and what to look at.
- Prefer boring, proven libraries. Python 3.12 with uv. No new frameworks.
- If any dependency fights you for more than 20 minutes (CUDA, COM, Comet CDP), take the fallback named in the spec and move on.
- Keep the observation-space idea visible: every probe writes llm.txt (exactly what the LLM sees) and metrics.json.
- As you build each channel, explain in 2-3 lines what it exposes and what it hides. Where there is a real trade-off, ask me.
- No screenshots to any cloud API. Keys in .env (gitignored). Never commit captured screen data.

## Build order
1. Repo skeleton: core/, platform/windows/, lab/, voice/, agent/, hud/; a config file for my aliases (e.g. my courses folder); .env.example.
2. Perception Lab mini: probes O1 (system state), O3 (UI Automation tree of the focused window), O5 (Comet over CDP with a separate --user-data-dir), O7 (Windows built-in OCR). Scenarios: YouTube playing in Comet, File Explorer, VS Code. One static HTML report showing every channel's llm.txt side by side, with tokens and capture latency.
3. Voice fast path: openWakeWord pre-trained wake word, Silero VAD, faster-whisper on GPU (fallback: Groq Whisper), a rule-based router, and intents for: open folder by alias, set device volume (pycaw), open a recent VS Code workspace by name, focus a window, dictate text into the focused window. TTS with pyttsx3; mute the mic while speaking.
4. HUD: a small always-on-top tkinter window showing transcript, route (fast or agent), per-stage timings and tokens.
5. Agent path: a tool loop on Groq (gpt-oss-120b; on rate-limit errors fall back to another Groq model, then Gemini Flash-Lite). Tools: browser_snapshot, browser_navigate, browser_click, browser_type, browser_media (play, pause, set volume), uia_snapshot, uia_invoke. Ask for spoken confirmation before anything that sends or deletes.
6. Eval script: run demo tasks D1-D6 and print pass/fail and per-stage latency.
7. README following the outline in the spec, with the report screenshot and the latency table.

Start by checking the Python version, GPU and CUDA availability, Comet's install path, and whether Comet opens a CDP port with a separate user-data-dir. Then show me the 10-minute plan.
```

## Decisions locked

These came from the Q&A and are fixed unless changed here. The right column is what each decision forces in the design.

| Area | Decision | What it forces |
| --- | --- | --- |
| Platforms | Windows, Ubuntu and macOS. Only a Windows 11 laptop is available now (i5-13450HX, RTX 3050 6 GB, 16 GB RAM, \~60% used by the OS and browser) | Windows first. Platform adapters exist from day one; Ubuntu and macOS are interface stubs until hardware is available |
| Brain | Hybrid | Wake word, VAD, STT, TTS and the fast-path router run locally. A cloud LLM handles multi-step tasks only |
| Budget | ₹0 per month, plus existing Sarvam AI credits used sparingly | Free tiers pooled behind one quota-aware router, with Sarvam as a capped paid fallback (see Provider pool). Rate limits still make observation size a hard constraint |
| Privacy | Text may go to the cloud, with redaction; images only as a last resort | Redaction runs before every cloud call. Password fields and user-listed apps are masked |
| Activation | Wake word, then a \~8 s follow-up window | Wake-word model always on; endpointing decides when a command ends |
| Languages | Indian-accented English and Hinglish (code-mixed) | STT is chosen by a bake-off on your own recorded voice, not by benchmarks |
| Talk-back | Conversational | Narration runs in parallel with actions and never blocks them. Echo cancellation and barge-in are required |
| Audio | Laptop mic and speakers, or a headset; quiet room | Echo cancellation must work on laptop speakers, the harder case |
| Latency | Simple commands ≤ 1.5 s from end of speech to action | Simple commands never wait on a cloud LLM |
| Task areas | System and windows, browser, files and text entry, coding | All four are in the prototype eval suite |
| Browser | Comet is the main browser (Chrome is the OS default); PDFs are read in Comet | Comet is the primary browser target |
| Browser profile | Use your main profile when the relevant window is already open there, or when you ask. Otherwise a separate agent profile is fine (e.g. playing a song) | Two browser channels: an extension in your main profile, and a controlled agent profile |
| Risky actions | Spoken confirmation before sending, deleting, sudo/admin, checkout or payment | A safety gate sits in front of the action executor |
| Passwords | The agent types them after a spoken confirmation | Secrets come from the OS credential store and are never sent to the LLM |
| Auto-login | User preference | A settings option, not a default |
| Idle lock | User preference: keep the lock and type it yourself, or the agent unlocks on voice | Voice unlock is possible only where the OS allows it (see Boundaries) |
| Setup | Voice-only, guided by the agent, using the OS's own voice control for security prompts | A voice-guided installer; one trigger to start it is unavoidable |
| Failure path | Ask you by voice, then ask permission to use vision, then use vision | No mouse-grid fallback. A failed task is reported out loud |
| Stack | Python for the prototype; Rust later for measured hot paths | Python-first probes; no premature optimisation |
| Time | No limit | Phases are gated by exit criteria, not dates |
| Last attempt | Local-only models gave poor latency and accuracy | Cloud reasoning is the default; local models only where they win on latency |

## Boundaries

Zero-touch starts after login, and the prototype runs on Windows only. Below is what the prototype covers, what it leaves out, and the platform walls the design has to route around.

**In scope for the prototype**

- Windows 11 on your laptop, with Comet, Spotify (web), File Explorer, VS Code, a terminal, Settings, and the audio, Wi-Fi and Bluetooth stack.
- The 15 eval tasks in the Eval suite section, covering all four task areas.
- Voice in and out: wake word, Hinglish-capable STT, conversational TTS, barge-in.
- Spoken confirmation for risky actions, and typing passwords taken from Windows Credential Manager.

**Out of scope for the prototype**

- Working Ubuntu and macOS adapters (their interfaces exist, nothing more).
- Checkout and payment flows. Adding to a cart is in scope.
- A no-LLM mouse-grid fallback. By your decision, a failed task is reported out loud, not rescued.
- Full-screen games, CAPTCHAs, and one-time codes sent to your phone.
- Fully offline reasoning, and recognising who is speaking.

**Platform walls and the design response**

| Wall | Where | Design response |
| --- | --- | --- |
| UAC prompts run on a secure desktop that normal apps can't see or click. Normal-privilege apps also can't drive elevated windows, such as an admin terminal | Windows | The agent runs unelevated. UAC prompts are handed to Windows Voice Access with a spoken instruction. Phase 0 checks that Voice Access can answer UAC on your machine |
| The sign-in and lock screens also run on the secure desktop, so the agent can't type your password there | Windows | On Windows the idle-lock preference becomes: lock off, or you unlock it yourself. Voice unlock is not possible there. A BitLocker PIN, if set, is always yours to type |
| Since Chrome 136, Chromium ignores remote-debugging flags on the default profile; they work only with a separate user-data directory ([Chrome blog](https://developer.chrome.com/blog/remote-debugging-port)) | Comet (Chromium-based) | Your main profile is reached through a browser extension. The agent profile is driven over the DevTools Protocol with its own data directory. Phase 0 confirms Comet behaves like Chrome here |
| Free tiers are rate-limited per account. Groq lists 30 requests and 8K tokens a minute for its large text models, and says exact limits are on each account's console ([Groq rate limits](https://console.groq.com/docs/rate-limits)) | All | At 8K tokens a minute, a 3K-token observation allows about two agent steps a minute on one model. Observation size is budgeted, and calls rotate across providers on rate-limit errors |
| Gemini's free tier uses submitted content to improve Google's products ([Gemini pricing](https://ai.google.dev/pricing)) | All | Redaction runs before every call. Apps you mark sensitive never go to free tiers that train on data |
| 6 GB of VRAM and about 6 GB of free RAM | Your laptop | No local LLM beyond a small routing model. STT and TTS together stay under 3 GB of VRAM |
| Conversational speech from laptop speakers is heard by the always-on mic | All | Acoustic echo cancellation in the audio front end. Barge-in fires only on speech left after cancellation |
| Switching Wi-Fi cuts the cloud LLM off mid-task | All | Network tasks run entirely on the local fast path |
| Setup can't be fully hands-free: something has to start the installer, and each OS guards its permission prompts | All | Voice-guided setup. One trigger starts it, then the agent tells you what to say to Windows Voice Access or macOS Voice Control at each prompt |
| On Wayland, AT-SPI can't give global screen coordinates ([GNOME issue](https://gitlab.gnome.org/GNOME/at-spi2-core/-/issues/158)), and GNOME 50 has no X11 session | Ubuntu (later) | Semantic actions go through AT-SPI. Coordinates and window positions come from a small GNOME Shell extension. Input goes through uinput (sudo once), which should also allow voice unlock; to verify |
| Accessibility and Screen Recording permissions can only be granted in System Settings | macOS (later) | Voice-guided setup through macOS Voice Control |

## Design principles

What the LLM can see decides what it can do. So every observation is designed, measured and budgeted like an API.

1. **Observation space first.** Each channel is built as a probe before it becomes a tool. The LLM sees only serialized, pruned text with stable element IDs, never raw dumps.
2. **Cheapest channel first.** Each step tries channels in order: OS or app API, then UI Automation tree, then browser DOM or accessibility tree, then local OCR, then vision. Each app family gets its default order from Phase 0 evidence.
3. **Two paths.** A fast path handles simple commands with no LLM: an intent matcher fills slots and calls an API directly. The agent path runs an LLM tool loop only for multi-step or open-ended tasks.
4. **Act on meaning, not pixels.** Prefer API calls, UI Automation patterns (Invoke, Value, Toggle, Select, ExpandCollapse, Scroll) and DOM actions. Clicking at coordinates is a last resort.
5. **Small, stable context.** Observe only the focused window, or the subtree the task needs. After the first read, send changes driven by UI events instead of full re-reads, and keep element IDs stable across steps.
6. **Images by consent.** No screenshot reaches a cloud model unless you approve it by voice. Local OCR and local element detection are tried first. An approved image is a cropped, downscaled region, not the full screen.
7. **Talk while acting.** Narration streams in parallel with actions. Saying "stop", or speaking over it, cancels both the speech and the current action.
8. **Verify cheaply.** After each action, check the expected result through the cheapest signal available: an API value, a UI Automation property or event, never a screenshot by default.
9. **Measure everything.** Every stage is timestamped. Every task leaves a replayable trace: audio, transcript, observations, LLM calls, actions and timings.
10. **Never fail silently.** On failure: ask you by voice, then ask before escalating to vision, then report out loud. No half-done state is left without a spoken explanation.

## Architecture

All audio stays on the laptop, and only the agent path calls a cloud model, so simple commands never wait on the network.

&#91;embedded content: voice agent architecture · 12 components, one cloud call\]

The fast path never touches the network, which is why Wi-Fi switching lives there. Memory and the tracer serve every box and are left out of the drawing.

**Components**

- **Audio front end:** mic capture, echo cancellation, wake word, voice activity detection (VAD) and endpointing.
- **STT:** a local GPU model produces the transcript. Cloud STT is a fallback only.
- **Router:** picks the fast path or the agent path within 50 ms, using rules plus a small local classifier.
- **Fast-path executor:** intent → slots → API call. No LLM.
- **Agent loop:** a cloud LLM with tools. Each turn: observe → decide → safety gate → act → verify.
- **Observation manager:** runs channels in cascade order, then prunes, serializes, redacts and enforces the token budget.
- **Action executor:** API, UI Automation pattern, browser, keyboard, and mouse as the last resort.
- **Safety gate:** spoken confirmation for risky actions. Secrets are injected from Credential Manager and never shown to the LLM.
- **Speech out:** streaming TTS with barge-in.
- **Memory:** aliases ("courses folder" → a path), app knowledge, recent projects, preferences.
- **Tracer:** per-stage timestamps and replayable traces.

**Latency budget: simple command** (target ≤ 1.5 s p95; budgets to verify in Phase 0)

| Stage | Budget |
| --- | --- |
| Endpointing: silence needed to decide you have stopped | 300–500 ms |
| STT final transcript (local GPU, short utterance) | ≤ 300 ms |
| Router | ≤ 50 ms |
| Execute through an API | ≤ 200 ms |
| Total | 850–1,050 ms, leaving headroom for p95 |

**Latency budget: one agent step**

| Stage | Budget |
| --- | --- |
| Observation capture and serialization | ≤ 150 ms |
| LLM time to first tool call (fast hosted model) | ≤ 800 ms |
| Action | ≤ 200 ms |
| Verification | ≤ 150 ms |
| Total per step | about 1.3 s; first spoken words within 1 s of end of speech |

Endpointing is the biggest lever on simple commands: a fixed silence timeout either cuts you off or adds dead time. Phase 0 compares a fixed timeout with a semantic end-of-turn check.

**Resource budget**

| Resource | Budget | Main consumers |
| --- | --- | --- |
| GPU VRAM | ≤ 3 GB | STT model, TTS model |
| Resident RAM | ≤ 1.5 GB | Python process, audio buffers, wake-word and VAD models |
| CPU while idle and listening | ≤ 3% | Wake word and VAD on one core |

**Model and library candidates** (Phase 0 benchmarks them; check current versions and free-tier terms before use)

| Role | Candidates |
| --- | --- |
| Wake word | openWakeWord (custom word, CPU) |
| VAD | Silero VAD |
| STT | faster-whisper with large-v3-turbo on GPU; smaller Whisper variants; Indic models such as AI4Bharat IndicConformer for Hinglish; Sarvam's STT (paid, capped); Groq-hosted Whisper as a cloud fallback (free, 20 requests a minute per [Groq](https://console.groq.com/docs/rate-limits)) |
| TTS | Kokoro-82M (local); Piper as a CPU fallback |
| Agent LLM | Groq free tier (e.g. gpt-oss-120b, Qwen3.8-27B); Gemini free tier (3.x Flash and Flash-Lite); OpenRouter free models; Sarvam-105B as the paid last resort; all behind one quota-aware router (see Provider pool) |
| Router | Rules plus a small local embedding classifier |
| OCR | Windows built-in OCR (Windows.Media.Ocr); RapidOCR as the cross-platform fallback |
| Local element detection | An OmniParser-style detector, if it fits the VRAM budget |
| Windows UI Automation | `uiautomation`, `pywinauto`, or raw `comtypes` UIA |
| Browser | A Manifest V3 extension with a local WebSocket or native-messaging bridge (main profile); Playwright over CDP (agent profile) |

## Provider pool

All cloud calls go through one quota-aware router. It spends free quota first and touches your Sarvam credits only when the free options are used up or clearly worse.

| Provider | Free allowance | Limit that binds | Trains on your data | Role in the pool |
| --- | --- | --- | --- | --- |
| Groq | Free plan, no card | About 30 requests and 8K tokens a minute per model; each model is its own bucket ([Groq](https://console.groq.com/docs/rate-limits)) | Check the terms | Primary agent LLM, rotating across gpt-oss-120b, gpt-oss-20b and Qwen3.8-27B. Hosted Whisper as free cloud STT |
| Gemini | Free tier on 3.x Flash and Flash-Lite models | Per model, per project | Yes, on the free tier ([Gemini pricing](https://ai.google.dev/pricing)) | Second agent LLM, for redacted, non-sensitive context only |
| OpenRouter | Model IDs ending in `:free` | 20 requests a minute; 50 a day, or 1,000 after a $10 lifetime top-up ([OpenRouter help](https://openrouter.zendesk.com/hc/en-us/articles/39501163636379)). Extra accounts add no quota ([OpenRouter limits](https://openrouter.ai/docs/limits)) | Depends on the upstream provider | Emergency overflow |
| Cerebras | Trial credit only; no free tier that renews ([Cerebras](https://inference-docs.cerebras.ai/support/rate-limits)) | Trial runs out | Check the terms | Phase 0 speed benchmark, not the steady pool |
| Sarvam AI | Your existing credits, which never expire ([Sarvam pricing](https://docs.sarvam.ai/api/getting-started/pricing)) | Your ₹ cap | Check the terms | Paid tier: Hinglish STT fallback and last-resort LLM |

**What Sarvam would cost** (current list prices; Sarvam changed prices during 2026, so the router reads them from config)

| Use | Price | Example | Per month |
| --- | --- | --- | --- |
| STT fallback only | ₹0.49 a minute, billed per second | 15 unsure Hinglish commands a day, 3 s each | about ₹11 |
| STT for every command | ₹0.49 a minute | 100 commands a day, 3 s each | about ₹74 |
| Last-resort LLM (sarvam-105b) | ₹10 input, ₹25 output per million tokens; introductory until the end of 2026 | 300 steps of 2,000 tokens in, 150 out (about ₹0.024 a step) | about ₹7 |
| Conversational TTS (Bulbul v4 Flash) | ₹2 per 1,000 characters | 2,000 spoken characters a day | about ₹120 |

So TTS stays local: conversational speech is the one use that would drain credits fast. An STT fallback and a last-resort LLM cost little.

**Routing rules**

1. **Local first.** Wake word, VAD, STT, TTS, the router and the fast path cost nothing and always run first.
2. **Filter by need and privacy.** Keep only models that support what the call needs (tool calling, context length, vision) and whose data policy fits the content. Sensitive apps never go to tiers that train on data.
3. **Track quota locally.** Keep a token bucket per provider and model, refreshed from rate-limit response headers. Estimate a request's tokens before sending, and skip any model that would refuse it.
4. **Pick the fastest eligible model**, by measured time to first token.
5. **One model per task.** Switch only after a rate-limit error or failure, because a different model behaves differently mid-task.
6. **Fail over at once** on rate-limit and server errors. Never wait and retry while you are waiting on the agent.
7. **Sarvam last, under a hard cap.** Its LLM runs only when the free pool is exhausted, and its STT only when the local transcript is low-confidence and code-mixed. Daily and monthly ₹ caps, spend logged per call, and a spoken warning at 80% of the cap.
8. **One account per provider.** Extra accounts don't raise OpenRouter's limits, and multiple accounts usually break provider terms.

**STT chain:** local Whisper first. On a low-confidence, code-mixed utterance, retry with Groq's hosted Whisper (free) or Sarvam (paid); the Phase 0 bake-off on your voice decides which comes second.

**Build or reuse:** Phase 0 compares LiteLLM's Router, an open-source gateway with per-model limits and fallbacks, against a small custom router. Sarvam's chat docs don't state OpenAI compatibility, so that needs checking.

**Open:** your monthly Sarvam cap. Until you set one, the default is ₹50.

## Observation and action channels

These are the ideas Phase 0 tests. Each channel shows the LLM a different slice of the screen, at a different cost in tokens, latency and privacy.

**Observation channels**

| ID | Channel | What the LLM gets | Weak spot | Windows | Ubuntu / macOS (later) |
| --- | --- | --- | --- | --- | --- |
| O1 | System state APIs | Small JSON: audio devices and volumes, Wi-Fi networks, Bluetooth devices, battery, brightness, installed apps | Settings only, no app content | Core Audio, WinRT Wi-Fi and Bluetooth, netsh, Start menu entries | wpctl, nmcli, D-Bus / CoreAudio, networksetup |
| O2 | Window list | Windows, titles, owning process, focus, z-order, monitor | Nothing inside the windows | Win32 window enumeration, UIA root | GNOME Shell extension / CGWindowList, AX |
| O3 | OS accessibility tree | Roles, names, values, states, supported actions and boxes, as an outline with IDs | Large trees; custom-drawn apps expose little | UI Automation | AT-SPI, no global coordinates / AX API |
| O4 | Browser extension, main profile | Accessibility-style snapshot of the active tab, URL, tab list, media elements | Extension must be installed; cross-origin frames | Manifest V3 extension in Comet | Same extension |
| O5 | DevTools Protocol, agent profile | Full accessibility tree, DOM, network, JS evaluation | Separate profile, so separate sign-ins | Playwright over CDP | Same |
| O6 | Web content through the OS tree | The page as UI Automation sees it | Slower and less detailed than the DOM | UI Automation on Comet | AT-SPI / AX |
| O7 | Local OCR of a region | Text lines with boxes | No roles or states; icons missed | Windows.Media.Ocr | Tesseract or RapidOCR / Apple Vision |
| O8 | Local element detection | Labelled boxes for icons and controls, as text | GPU cost; label quality | OmniParser-style model | Same |
| O9 | Screenshot to a cloud vision model | The image itself, after your approval | Tokens, privacy, rate limits | Cropped region capture | Portal or Shell extension / ScreenCaptureKit |
| O10 | UI events | Focus changes, structure changes, windows opening and closing, as diffs | Event floods need debouncing | UIA event handlers, WinEvents | AT-SPI events / AX notifications |
| O11 | Personal context | Aliases, recent files and projects, preferences | Goes stale unless refreshed | Recent items, VS Code recent workspaces | Same idea |

**Action channels, in preference order**

| ID | Channel | Examples | Windows mechanism | Note |
| --- | --- | --- | --- | --- |
| A1 | Shell, CLI and URIs | Open a folder, open VS Code on a project, open a Settings page | `start`, PowerShell, `code <path>`, `ms-settings:` URIs | Fastest; needs no UI |
| A2 | OS APIs | Set a device's volume, join a Wi-Fi network, toggle Bluetooth | Core Audio, WinRT | Exact and easy to verify |
| A3 | Accessibility actions | Press a button, fill a field, expand a menu, scroll | UIA patterns | No coordinates needed |
| A4 | Browser actions | Click by element ID, fill a form, set `video.volume` | Extension messages or CDP | Works on background tabs |
| A5 | Keyboard | Shortcuts, Unicode typing, paste for long text | SendInput, clipboard | Needs the right window focused |
| A6 | Mouse at coordinates | Click a detected icon | SendInput, DPI-aware | Last resort; always verify after |

## Phase 0: Perception Lab

Phase 0 builds no agent. It builds probes that capture the same screen through every channel and show you, side by side, exactly what an LLM would receive.

**Scenarios** (real screen states on your laptop, set up once and re-captured on demand)

1. Comet with a YouTube video playing and other tabs open.
2. An Amazon search results page, and a product page.
3. Spotify's web player in Comet with search results showing.
4. File Explorer open at Documents.
5. VS Code with a project open and its terminal panel showing.
6. Windows Settings on the Wi-Fi page, and the quick-settings flyout.
7. A PDF open in Comet.
8. Two images side by side in Comet, for the visual task.

**What each probe writes per scenario**

- `llm.txt`: the exact text the LLM would receive. This is the file you read.
- `raw.json`: the unpruned capture, for debugging.
- `metrics.json`: the measurements below.

**One observation record for every probe**

```
Observation {
  channel, scenario, captured_at,
  capture_ms, serialize_ms,
  tokens,          # counted with the target model's tokenizer
  elements: [ {id, role, name, value, states, actions, bbox?} ],
  llm_text,        # exactly what the model sees
  redactions,      # what was masked, and why
  errors
}
```

**Measured per channel and scenario**

| Metric | Why it matters |
| --- | --- |
| Tokens in `llm.txt` | Free-tier per-minute limits make this the binding constraint |
| Capture latency, p50 and p95, cold and warm | Adds directly to every agent step |
| Elements before and after pruning | Shows what the pruning rules throw away |
| Actionable share | Fraction of elements with a usable action; a tree you can't act on is half useful |
| Target recall | Whether the channel exposes the elements the task needs, e.g. YouTube's volume control. Each scenario has a hand-labelled target list |
| Comprehension score | An LLM answers fixed questions from `llm.txt` alone ("what is playing?", "which ID adds this to the cart?"). This measures how the observation shapes behaviour |
| Redaction hits | What would have leaked without masking |

**Serialization variants to compare:** indented outline, JSON, and one compact line per element; full tree, interactive-only, visible-only and focused-window-only; depth caps; text truncation lengths.

**Voice lab, run in parallel**

- Record about 60 of your own utterances from the eval suite, half in Hinglish, on the laptop mic and on a headset.
- STT bake-off, including Sarvam's STT and Groq's hosted Whisper: word error rate, intent and slot accuracy, latency, VRAM and cost per model.
- Endpointing: fixed silence timeouts against a semantic end-of-turn check, scored on cut-offs and added delay.
- TTS: time to first audio, naturalness, and echo cancellation while it plays on laptop speakers.
- Wake word: false triggers per hour while you talk normally, and misses over 50 tries.

**Gate to leave Phase 0:** the channel × scenario matrix filled in, the voice lab results, and your written choice of default cascade per app family, with reasons.

## Eval suite

Fifteen tasks define "works": your ten, made unambiguous, plus five added to cover the coding, dictation and window tasks you chose. Every phase gate is scored on this table.

| # | You say | What the agent does | When it's ambiguous | Channels | Passes when |
| --- | --- | --- | --- | --- | --- |
| 1 | "Open my courses folder" | Opens the folder you call "courses" in File Explorer | First time: asks which folder, then remembers the alias | O11, A1 | Explorer shows that folder |
| 2 | "Open VS Code with the scrapers project I was recently working on" | Opens the most recent VS Code workspace whose name contains "scrapers" | Several matches: reads them out and asks | O11 (VS Code recent workspaces), A1 | VS Code title shows the project |
| 3 | "I want to buy a trimmer; I can't decide which is best. I want it good-looking and feature-rich" | Shortlists 3 trimmers, compares features, judges looks, opens the pages, speaks a recommendation | Asks your budget once. Judging looks needs vision, so it asks first | O5 or O4, O9, A4 | 3 options spoken with reasons; pages open |
| 4 | "Which of these two parrots looks more graceful?" | Compares the two images on screen and gives a reasoned opinion | "These" means the images in the active window. Needs vision (see open questions) | O4 to locate, O9 | Answer picks one and says why |
| 5 | "Play Na Na Na by Akon on Spotify in Comet" | Opens Spotify web in Comet (agent profile allowed), searches, plays the top match | The exact title may differ: it says what it found before playing | O5, A4 | Track playing; title spoken |
| 6 | "Add a Hauser Tech 5 to my Amazon cart" | In your main profile, searches Amazon, picks the matching listing, adds one to the cart | Several variants or sellers: reads the top two and asks. Never checks out | O4, A4 | Cart has the item |
| 7 | "Set speaker volume to 3%" | Sets the built-in speakers to 3% | "Speaker" maps to the built-in output device | O1, A2 | Device volume is 3% |
| 8 | "Set headset volume to 3%" | Sets the headset output to 3% | Headset not connected: says so | O1, A2 | Device volume is 3% |
| 9 | "Set the volume of the YouTube video that's playing to 50%" | Sets YouTube's own player volume to 50% in the tab that is playing | Several audible tabs: picks the YouTube one | O4, A4 | Player volume is 50% |
| 10 | "Switch Wi-Fi to another available network" | Joins the strongest other saved network | No saved network in range: lists open ones and asks. Runs fully local, because the cloud drops during the switch | O1, A2 | Different network, internet reachable |
| 11 | "Switch to VS Code", then "close this window" | Focuses VS Code, then closes the focused window | An unsaved-changes prompt: reads it out and asks | O2, A3 or A5 | Right window focused, then closed |
| 12 | "Type this into Claude Code: …" | Types the rest of the utterance into the focused terminal without pressing Enter | Everything after "type this" is text, not a command | A5 | Exact text appears; nothing sent |
| 13 | "Turn on Bluetooth and connect my headset" | Enables Bluetooth and connects the paired headset | Several paired headsets: asks which | O1, A2 | Headset is the active output |
| 14 | "Summarise the PDF I have open" | Reads the PDF text in Comet and speaks a 3–4 sentence summary | Long PDF: summarises the visible section first and offers more | O4, LLM | Summary matches the document |
| 15 | "Open the latest file in Downloads" | Opens the newest file in Downloads with its default app | An installer or script: confirms before opening | O1, A1 | The file opens |

## Phases and exit criteria

Six phases, each closed by a measurable gate rather than a date. Phases 0–3 are the prototype; Phases 4–5 are the full application.

1. **Phase 0: Perception and Voice Lab.** Probes O1–O9 on the eight scenarios, the voice lab, and the report. Gate: matrix filled in, and your cascade choice per app family written down.
2. **Phase 1: Voice fast path.** Wake word → STT → router → API executor for tasks 1, 7, 8, 10, 11, 13 and 15, with conversational TTS, barge-in and traces. Gate: those tasks pass, simple commands ≤ 1.5 s p95, intent accuracy ≥ 95% on your recorded commands.
3. **Phase 2: Agent loop.** LLM tool loop over the chosen channels, the Comet extension, the safety gate, memory aliases and provider rotation. Gate: ≥ 70% of the eval suite passes, median observation ≤ 1,500 tokens, no unapproved images.
4. **Phase 3: Recovery and vision.** Ask by voice, then ask approval, then use vision; local OCR and element detection; recovery tested by injecting failures. Gate: tasks 3 and 4 pass, and every injected failure ends in a spoken explanation.
5. **Phase 4: Full Windows app.** Background service with autostart, voice-guided setup, preferences (auto-login, idle lock), Rust rewrites of measured hot paths, saved skills for repeated tasks. Gate: ≥ 90% eval pass, and one full working day logged with zero keyboard or mouse input.
6. **Phase 5: Ubuntu, then macOS.** Adapters for AT-SPI plus a GNOME Shell extension, then the macOS Accessibility API. Gate: the eval suite passes at the Windows level on each.

## Risks and open questions

The biggest risk is the ₹0 budget: free tiers can tighten without notice, and they cap how much the agent can see per minute.

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Free tiers shrink, change models or disappear | The agent path stops working | Quota-aware router over several free providers, with Sarvam as the capped fallback; the fast path keeps working offline |
| Per-minute token caps | Multi-step tasks stall on rate-limit errors | Token budget per observation, event-driven diffs, rotation across providers |
| Free tiers that train on submitted content | Private screen text leaves your control | Redaction, and sensitive apps kept away from those tiers |
| Hinglish STT accuracy | Wrong intents | Bake-off on your own voice; read-back when the transcript's confidence is low |
| Echo from laptop speakers during conversational speech | The agent hears itself; false barge-ins | Echo cancellation tested in Phase 0; headset as the fallback |
| Comet differs from Chrome (extension rules, DevTools access) | Browser channel breaks | Phase 0 verifies on Comet; Chrome kept as a second target |
| Large accessibility trees in Electron apps and browsers | Slow captures, token blow-ups | Focus-scoped capture, depth caps, caching |
| Wi-Fi switch mid-task | Cloud model unreachable | Network tasks run locally only |

**Open questions for you**

- [ ] Should a request that is visual by nature ("which parrot looks more graceful?") count as approval for vision, or should it still ask?
- [ ] What should the wake word be? A distinctive multi-syllable phrase gives fewer false triggers.
- [ ] Which Windows version and edition is installed (`winver`)? Is BitLocker on, and does it use a PIN?
- [ ] Which apps or sites are sensitive and must never reach a cloud model?
- [ ] When will an Ubuntu or macOS machine be available for Phase 5?

## Sources

- [Changes to remote debugging switches to improve security](https://developer.chrome.com/blog/remote-debugging-port), Chrome for Developers
- [Rate limits](https://console.groq.com/docs/rate-limits), GroqCloud docs
- [Gemini Developer API pricing](https://ai.google.dev/pricing), Google AI for Developers
- [Need window-based atspi\_generate\_mouse\_event](https://gitlab.gnome.org/GNOME/at-spi2-core/-/issues/158), GNOME at-spi2-core issue
- [Perplexity introduces Comet browser](https://siliconangle.com/2025/07/09/perplexity-introduces-comet-browser-ai-powered-automation-tools/), SiliconANGLE (Comet is Chromium-based and runs Chrome extensions)

* [Pricing](https://docs.sarvam.ai/api/getting-started/pricing), Sarvam AI docs
* [Limits](https://openrouter.ai/docs/limits), OpenRouter docs, and [free-tier limits](https://openrouter.zendesk.com/hc/en-us/articles/39501163636379), OpenRouter help centre
* [Rate limits](https://inference-docs.cerebras.ai/support/rate-limits), Cerebras Inference docs
