# 02

A local-first desktop AI assistant for Windows. It chats, remembers facts and conversations, uses approved tools, reads the web, controls a few desktop actions, and can run with a terminal UI, a PySide6 chat window, a floating avatar, a command-center HUD, or voice.

This follows the 12-phase master plan, with `DEX.txt` as the original build order. The current build covers the core brain, safety work, Phase 4 UI, Phase 6 agent engine, Phase 7 background tasks with time budgets, resume, natural-language controls, routines, quiet hours, and model-unavailable pause/retry, Phase 8 research and coding agents, Phase 9 browser and desktop control, Phase 10 HUD and avatar states, Phase 11 agent organization and governance, Phase 12 release packaging, a workspace undo journal, voice, and plugins.

## Status

Done:

- Ollama provider behind a `Provider` interface, with model and host from config
- System prompt in `brain/system_prompt.md`, not hardcoded in Python
- SQLite conversations, messages, notes, core facts, and action log
- Core facts injected into the prompt, with a key index and `recall_memory`
- `think`-tag filtering so reasoning text never reaches the UI or speech
- Tool registry with SAFE / CONFIRM / BLOCKED permissions
- Argument validation, per-tool timeouts, honest result words, and an action log
- Repeat-call guard inside one agent run
- Untrusted-content wrapper for web pages, search results, and file reads
- Tool short descriptions and a 12-tool budget for small local models
- Web search and readable page fetching over plain HTTP
- Text CLI with Rich
- PySide6 chat window with confirmation dialogs, live activity panel, memory panel, and Stop button
- Settings dialog for model, host, owner, timezone, steps, planner, task budget, quiet hours, wake behavior, OBS host/port, browser sites/headless/path, accent color, reduced motion, and the show/hide hotkey
- Planner, executor, observer, and verifier orchestration with retries and cancellation
- Background task runner with persisted checkpoints, time budgets, manual and automatic resume, and a Tasks dialog
- File-defined agents in `agents/` with background-tool restrictions and per-agent time/step budgets
- Deep research tasks that plan questions, read public pages, check every quote in code, and save a cited report
- Coding agent workflow: repository inspection, diff proposal, explicit approval, Git checkpoint, and pytest in a restricted copy
- Approved-site browser automation through headless Edge/Chrome DevTools Protocol, with readable page text and sensitive-field protection
- Desktop app control: open or focus running apps, politely close apps by name, and list open windows, with three independent self-protection checks
- Volume and brightness controls with exact-level and relative-step semantics
- Routines for reminders, instructions, and background tasks, with once/daily/weekly/monthly/interval/idle/startup schedules, a Routines dialog, and quiet hours
- Undo journal for workspace file create, write, delete, and move operations, plus settings changes
- Floating always-on-top pet orb with drag, hide/show chat, and saved position
- Anime-style avatar window (transparent, always-on-top, draggable) with idle,
  listening, thinking, speaking, working, confirming, success, error, cancelled,
  sleeping, and offline states; hide/show hotkey and tray menu
- Command-center HUD with CPU/RAM/GPU gauges, a transcript-style log, and task/routine panels with next-run times
- System tray with chat, command center, clipboard helper, avatar, hide-all, and quit actions
- Global show/hide hotkey (`HUD_HOTKEY`, default `Ctrl+Alt+H`), avatar hotkey
  (`AVATAR_HOTKEY`, default `Ctrl+Alt+A`), hex accent theme, and reduced-motion option
- Clipboard helper that can translate, summarise, explain, or fix copied text
- Voice input with Vosk, energy-based VAD, and the wake word "02"
- Speech output with Kokoro-82M (82M parameter zero-shot TTS), OmniVoice (voice cloning), with pyttsx3 fallback
- Plugin loader: drop a `.py` file into `plugins/` to add tools
- Optional OBS control with confirmations
- Windows auto-start via `AUTO_START` (toggle in Settings)
- Global emergency-stop hotkey (`EMERGENCY_STOP_HOTKEY`, default `Ctrl+Alt+E`) that stops the current agent run
- Optional semantic memory with ChromaDB or SQLite fallback
- Optional phone dashboard with pairing key, rate-limited login, and expiring tokens
- Release packaging: PyInstaller spec, icon generator, version resources, build script, and Inno Setup script
- 195 pytest tests passing

Not built yet:

- None remaining from the master plan

## Requirements

- Windows 10/11
- Python 3.11+
- [Ollama](https://ollama.com) running locally
- A tool-capable model
- Microsoft Edge or Google Chrome for approved-site browser automation

The machine is currently configured to use the already-installed `bonsai-2:9b`. The example config suggests `qwen3:8b`; the master plan's target is `llama3.1:8b`. Measure a few replies before pulling a larger model.

## Setup

The `py` launcher works even if the `python` command points at the Microsoft Store stub.

```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ui.txt
pip install -r requirements-dev.txt
copy .env.example .env
```

For voice:

```bash
pip install -r requirements-voice.txt
python -m voice.setup
```

`voice.setup` downloads the small English Vosk model (about 40 MB) into `data/models/`. It is local and free; no audio leaves the machine.

## Run

```bash
python main.py
```

Other modes:

```bash
python main.py --ui
python main.py --pet
python main.py --hud
python main.py --voice
python main.py --session work
python main.py --clear
python main.py --diagnose
```

If `python` opens the Microsoft Store, use `.venv\Scripts\python.exe main.py` instead.

The window shows a live Activity panel for tool calls and result words. Use Stop to cancel between agent steps, and Memory to review stored facts and notes; facts can be forgotten from the dialog.

Settings writes non-secret options to `.env` and asks for a restart. Secrets such as the OBS password stay in `.env` and are never shown in the dialog.

## Agent engine

Simple requests run as one step. Requests with sequencing words such as "first", "then", or "finally" are planned into up to 10 goals. Each goal runs through the same tool loop and safety contract, the observer records the real output, and the verifier checks the last tool result. A failed step retries up to 3 times with the failure as feedback, then the task stops with a clear failure message. The Stop button cancels between model turns and tools; a tool call already running cannot be interrupted safely.

Background tasks run through the same orchestrator in a worker thread. Use the Background button to start one, and the Tasks button to see status, cancel the running task, resume an interrupted or budget-stopped task, or read its result. Only one background task runs at a time. A checkpoint is saved after the plan and after every step. A task has a time budget (15 minutes by default, `TASK_BUDGET_MINUTES`); when it expires, 02 stops before the next step and saves the work completed so far. A resumed task skips steps already recorded in its checkpoint. Interrupted tasks resume automatically when the UI starts; a task fails after 3 interruptions. If Ollama or the model becomes unavailable, the task pauses and retries every 5 minutes instead of failing; cancel it from the Tasks dialog if needed.

## Routines and quiet hours

Ask 02 to schedule a reminder, instruction, or background task. The `add_routine` tool supports `once`, `daily`, `weekly`, `monthly`, `interval`, `idle`, and `startup` schedules. Examples:

```text
remind me every day at 09:00 to stretch
every Friday at 17:00, write a short week summary
run a background task every 30 minutes to check the workspace
if I have been idle for 45 minutes, suggest a short break
```

A single scheduler thread checks due routines while the UI is running. Reminders appear in the chat and Activity panel; instructions and tasks start through the normal background task runner, so their tools still follow the safety contract. `startup` routines fire once per app launch, `once` routines disable after firing, and `idle` routines wait for the configured quiet spell after your last message or background task. Missed routines are skipped after a grace window: 2 hours for reminders, 45 minutes for instructions, and 6 hours for tasks.

Quiet hours default to 23:00-07:00 and can be changed in Settings (`QUIET_HOURS_ENABLED`, `QUIET_HOURS_START`, `QUIET_HOURS_END`). During quiet hours, reminders still appear visually but are not spoken, and instructions/tasks run without chat announcements beyond the Activity panel. Use the Routines button to review or delete scheduled routines.

## Voice

In voice mode, say the wake word followed by the request:

```text
02, what time is it
zero two, open notepad
```

If you say only "02", 02 listens for the next utterance as the command. The recognizer also accepts common mishearings such as "zero two", "zero 2", "zero do", "oh two", and "o2".

Set `WAKE_REQUIRED=false` in `.env` to talk without the wake word. Set `MIC_DEVICE` to a device index from `python -c "import sounddevice; print(sounddevice.query_devices())"` if the default microphone is wrong.

Voice currently runs sequentially: listen, answer, speak. There is no push-to-talk hotkey yet, and no self-echo problem because the microphone is not open while 02 speaks. In the desktop UI, the Listen button performs one listening turn; it sends the recognized text through the normal chat flow.

## Command center and avatar

`--hud` opens the command center; from the desktop window, use the Command center button or tray menu. The HUD refreshes system gauges every 2 seconds, shows CPU, RAM, and NVIDIA GPU utilization when `nvidia-smi` is available, and keeps a transcript-style log of conversation and tool activity. The Tasks and Routines tabs list recent background tasks and routines with their next run times.

The floating avatar is draggable, always on top, and saves its position. It changes between idle, listening, thinking, and speaking. In the desktop window, thinking starts when a request is sent and speaking briefly follows a reply; the Listen button changes it to listening while the microphone is open. When launched with `--pet`, the chat window is hidden by default; the global show/hide hotkey or tray menu brings it back.

A system tray menu can show or hide the chat, open the command center or clipboard helper, toggle the avatar, hide all windows, or quit 02. `HUD_HOTKEY` controls the global hotkey, and `THEME_COLOR` accepts a hex accent color such as `#4da3ff`. Set `REDUCE_MOTION=true` to reduce avatar motion and blinking.

The Clipboard helper shows the current clipboard and offers Translate, Summarise, Explain, or Fix. Selecting an action sends a prompt containing the copied text to 02; it does not send data anywhere except your local Ollama model and normal approved tools.

## Skills system

`skills/` contains reusable skill modules. Each skill declares its identity, allowed tools, safety level, instructions, and intensity mode (lite/full/ultra). Skills are loaded from `skills/` and operate through a context that provides tools, memory access, and an output callback — keeping skill logic separate from host adapters (CLI, PySide6, phone dashboard).

Built-in skills include coding, code review, security audit, repository audit, technical debt tracking, research, Linux, news, open-source projects, anime/media research, and documentation. Each skill adapts its behavior to the configured intensity level (lite = minimal, full = standard, ultra = thorough).

## Agent organization (`org/`)

`org/` defines the agent organization layer on top of the existing agent engine. It defines agents, roles, goals, projects, tasks, assignments, dependencies, approvals, budgets, and activity events. Specialist agent definitions include researcher, coder, reviewer, tester, security auditor, documentation writer, and project manager.

An agent adapter interface lets an agent run through the local Ollama provider or an external runtime when explicitly configured. The existing orchestrator (planner/executor/observer/verifier) is reused as the execution engine, with per-agent model settings, tool budgets, time budgets, retry limits, and model settings.

## Governance & safety (`governance/`)

`governance/` enforces safety policy for agents and skills:

- **PolicyEngine**: checks whether a tool, website, repository, or command is allowed for a given agent based on its configured allowlists.
- **BudgetEnforcer**: tracks per-agent tool-call counts and elapsed time, enforcing tool budgets, time budgets, and retry limits.
- Approval records are stored with requester, action, reason, timestamp, and final result.
- Argument redaction (`redact_arguments`) hides sensitive fields in logs and confirmation prompts.

## Heartbeat & event-driven work (`heartbeat/`)

`heartbeat/` provides a heartbeat monitor that records heartbeats to the database and dispatches trigger-based events. Supported triggers: startup, scheduled, interval, idle, file_change, task_completed, task_failed, and manual. The monitor respects quiet hours, cancellation, emergency stop, task budgets, and the one-task-at-a-time limit unless concurrency is explicitly enabled. Checkpoints are saved after planning and each step, and interrupted tasks resume safely without repeating completed destructive actions.

## Personal knowledge & research

Semantic memory (`brain/semantic_memory.py`) stores facts with embeddings using ChromaDB when available, falling back to a SQLite vector store with a deterministic embedding function. Research sources store source URL, title, publication date, retrieval time, quote, confidence, and verification status. Research reports cite sources and include a verification pass. Facts, quotes, summaries, and untrusted web content are clearly distinguished.

## Project layout

```text
main.py                 entrypoint, CLI loop, startup checks
config.py               environment config and paths
agent/
  planner.py            breaks complex requests into validated goals
  executor.py           runs one goal through the tool loop
  observer.py           records real step output
  verifier.py           checks the last tool result
  orchestrator.py       plans, executes, retries, cancels, and answers
browser/
  controller.py         isolated CDP browser, navigation, text, and form filling
  service.py            approved sites, untrusted reads, and field policy
tasks/
  runner.py             one background task with checkpoints, budgets, and resume
  tools.py              task status, stop, write-up, amend, and start-research tools
agents/
  loader.py             Markdown agent-file parsing and background safety checks
  researcher.md         background research instructions, tools, and budget
  coder.md              coding instructions, tools, and budget
research/
  agent.py              plan, investigate, review, write, and verify research stages
  verification.py       code-checked quote matching against saved page text
  store.py              saved public pages used as evidence
  models.py             Finding data model
coding/
  repo.py               protected paths, Git checkpoints, and repository index
  agent.py              proposal, diff, approval, apply, and test workflow
  tools.py              inspect/propose/apply/status coding tools
routines/
  schedule.py           once/daily/weekly/monthly/interval/startup scheduling
  engine.py             one scheduler thread with grace windows and quiet hours
  quiet_hours.py        quiet-hours window parsing and checks
  tools.py              add/list/remove routine tools
undo/
  journal.py            SQLite undo journal for workspace file changes
brain/
  agent.py              single-run tool-calling loop, repeat guard, think filter
  llm.py                compatibility wrapper around the provider
  provider.py           Provider interface and Ollama implementation
  memory.py             SQLite messages, facts, notes, actions, tasks
  prompts.py            loads the prompt template
  system_prompt.md      personality and rules
  text.py               think-tag filtering
security/
  untrusted.py          marks web and file text as data
tools/
  registry.py           permissions, validation, timeouts, result words, redaction
  system.py             time, Notepad, screenshots
  browser.py            website, approved-site browsing, reading, and form tools
  desktop.py            process/window listing, app focus, polite close
  media.py              volume and brightness controls
  notes.py              facts, notes, recall, memory listing
  web.py                web search and readable page fetching
  obs.py                optional OBS WebSocket controls
  files.py              workspace file operations and undo
  plugins.py            plugin discovery and loading
plugins/
  word_count.py         example plugin
voice/
  listen.py             Vosk recognition, VAD, wake word
  setup.py              downloads the Vosk model
  speak.py              OmniVoice zero-shot TTS with pyttsx3 fallback
ui/
  window.py             PySide6 chat, voice input, activity, memory dialog, Stop
  avatar.py             anime-style avatar window (transparent, draggable)
  hud.py                command-center HUD with metrics, transcript, tasks, and routines
  pet.py                floating avatar with saved position and state colors
  tray.py               system tray menu and icon
  clipboard.py          clipboard preview and Translate/Summarise/Explain/Fix actions
  metrics.py            CPU, RAM, and NVIDIA GPU sampling
  hotkey.py             global hotkey parsing and Windows registration
  win_hotkey.py         global hotkey registration on Windows
  text_actions.py       prompt templates for clipboard actions
  autostart.py          Windows Run-key auto-start registration
  emergency.py          emergency-stop manager
  settings.py           settings form that updates .env
  tasks.py              background task list, cancel, resume, and result viewer
  routines.py           scheduled routine list and deletion
data/                   02.db, screenshots, Vosk model (gitignored)
workspace/              the only folder file tools can touch (gitignored)
web/                    earlier TypeScript web prototype, for reference
```

The old `data/dexter.db` is renamed to `data/02.db` automatically on first start, preserving existing history and notes.

## Safety contract

Every tool call follows the same path:

1. Validate the tool name.
2. Validate arguments against the declared schema.
3. Check the permission tier.
4. Ask the user for confirmation when the tier is CONFIRM.
5. Run with a timeout.
6. Capture the real result.
7. Report one of `done`, `unverified`, `failed`, `ask`, or `started`.
8. Log the call and result.

The model cannot approve its own actions; confirmation comes from the CLI prompt or a PySide6 dialog. There is intentionally no shell or arbitrary-code tool.

Web pages, search results, and file contents are wrapped as untrusted data. Instructions inside them must be reported, not followed.

## Tools and permissions

| Permission | Tools |
| --- | --- |
| SAFE | `get_current_time`, `open_website`, `open_notepad`, `browse_website`, `read_browser_page`, `list_open_apps`, `get_volume`, `set_volume`, `get_brightness`, `set_brightness`, `save_note`, `list_notes`, `remember_fact`, `list_memory`, `recall_memory`, `list_workspace_files`, `read_file`, `web_search`, `read_web_page`, `inspect_repository`, `propose_code_change`, `coding_status`, `obs_status`, `obs_list_scenes`, `add_routine`, `list_routines` |
| CONFIRM | `take_screenshot`, `open_app`, `close_app`, `fill_browser_form`, `write_file`, `move_file`, `delete_file`, `undo_last`, `forget_fact`, `remove_routine`, `apply_code_change`, `obs_switch_scene`, `obs_start_stream`, `obs_stop_stream`, `obs_start_recording`, `obs_stop_recording`, `obs_toggle_mute` |
| BLOCKED | not registered; there is intentionally no shell or arbitrary-code tool |

In the PySide6 UI, task tools also include `task_status`, `stop_task`, `write_up_task`, `amend_task`, and `start_research`. They are SAFE and only control the local background task runner.

File tools are jailed to `workspace/`. Attempts to use `..` or absolute paths outside it are rejected.

Coding tools are jailed to `CODING_DIR` (default `workspace/`). They refuse to touch `.git`, `security/`, `undo/`, `agents/`, `.env`, `.env.example`, `config.py`, `main.py`, `tools/registry.py`, or `tools/files.py`. `propose_code_change` is SAFE because it only reads and returns a diff; applying always requires confirmation.

`write_file`, `move_file`, `delete_file`, and `undo_last` journal workspace changes in `undo_journal`. Undo restores the last pending create, write, delete, move, or settings change; files over 1 MB are excluded from undo. Settings changes save a copy of the previous `.env`; restart 02 after undoing them.

## Web tools

`web_search` uses Bing RSS results and returns titles, links, and snippets. `read_web_page` fetches a URL and extracts readable text, capped by `max_chars`. Both are read-only and SAFE. They reject private and loopback addresses, and every redirect is resolved and rechecked before the next request.

These tools use plain HTTP, so JavaScript-heavy pages may return little text. Use `open_website` to show the page in the normal browser, or `browse_website`/`read_browser_page` for approved pages that need JavaScript. To swap search providers, edit `web_search` in `tools/web.py`.

## Browser and desktop control

Browser automation uses an isolated headless Edge or Chrome profile through the Chrome DevTools Protocol. It does not use Playwright. Add approved domains in `.env`; exact domains and their subdomains are allowed:

```text
BROWSER_ALLOWED_SITES=example.com,docs.python.org
BROWSER_HEADLESS=true
BROWSER_PATH=
```

`BROWSER_PATH` can point to a specific browser executable. With no approved sites, browser tools refuse to navigate. `browse_website` navigates to an approved URL and returns the title and readable text; `read_browser_page` reads the current approved page. Page text is wrapped as untrusted data. Redirects are checked against the allowlist before their content is returned.

`fill_browser_form` fills named fields without submitting. It always asks for confirmation, hides values from the prompt and action log, refuses password, payment, token, OTP, CAPTCHA, and similar sensitive fields, and does not attempt CAPTCHA bypasses or spam. Only use it on forms you are allowed to fill.

`open_app` focuses an app if it is already running and only launches it otherwise. `close_app` asks politely with a normal window-close message and never force-kills. It refuses to close 02 itself using three independent checks: the same process tree, a command line pointing at the 02 entrypoint, and the same executable file.

`get_volume`, `set_volume`, `get_brightness`, and `set_brightness` report real levels. Pass `level` to set an exact 0-100 value, or `change` to step relatively. If neither is given, the tool asks instead of guessing. Brightness depends on hardware support; unsupported monitors return a clear failure instead of pretending.

## Research agent

`agents/researcher.md` defines a background research agent. Ask for research in the UI or use `start_research`; the task runs through the normal background runner and appears in the Tasks dialog. The researcher plans questions, opens relevant pages, reviews gaps, writes a report, and verifies it.

A finding is only kept when it contains a claim, a page URL, and an exact quote from that page. `research/verification.py` checks the quote against saved page text in code; a search snippet is never treated as evidence. Hallucinated or unsupported findings are omitted, and the report lists the gaps and verification counts. Saved pages live in `data/research/`.

The researcher gets only `web_search` and `read_web_page`. It cannot use acting tools or read private memory. Its file sets a 10-minute and 6-step budget; the task budget can shorten that further.

## Coding agent

`agents/coder.md` defines the coding workflow. `inspect_repository` finds relevant files, and `propose_code_change` asks the model for a unified diff and a summary without writing anything. Applying a proposal requires explicit confirmation in `apply_code_change`.

Before applying, 02 checks that the repository has not changed since the proposal, creates a Git checkpoint under `refs/02/checkpoints/`, and writes the proposed files. It then copies the repository to a temporary workspace and runs `pytest -q` there, so tests do not modify the real repository. The result includes the real test command and output.

Coding is limited to the Python projects under `CODING_DIR` (default `workspace/`). The agent cannot edit `.git`, `security/`, `undo/`, `agents/`, `.env`, `.env.example`, `config.py`, `main.py`, `tools/registry.py`, or `tools/files.py`. When the coding folder is this project itself, its own agent, brain, coding, research, routine, security, task, tool, UI, plugin, and undo code are also protected. Python edits must parse with `ast`. A failed test leaves the applied change in place for inspection; use the checkpoint ref to review or recover.

## OBS setup

OBS control is optional. In OBS, open `Tools > WebSocket Server Settings`, enable the server, and set a password. Then put the same values in `.env`:

```text
OBS_HOST=127.0.0.1
OBS_PORT=4455
OBS_PASSWORD=your-password
```

If OBS is not running, the OBS tools return a clear connection error instead of crashing. Starting or stopping a stream always requires confirmation.

## Speech Output (OmniVoice + Kokoro)

Speech output uses a chain of TTS engines with automatic fallback:

1. **Kokoro-82M** (default, tried first) — 82M parameter zero-shot TTS, extremely lightweight, runs on CPU, no voice cloning needed
2. **OmniVoice** — zero-shot TTS with voice cloning, 600+ languages, larger model
3. **pyttsx3** — system TTS fallback

Set these in `.env`:

```text
# Kokoro (primary, lightweight)
KOKORO_ENABLED=true
KOKORO_VOICE=af_heart
KOKORO_LANG_CODE=a
KOKORO_SPEED=1.0

# OmniVoice (fallback, with voice cloning)
OMNIVOICE_ENABLED=true
OMNIVOICE_REF_AUDIO=
OMNIVOICE_REF_TEXT=
OMNIVOICE_DEVICE=cpu
OMNIVOICE_DTYPE=float32
```

### Kokoro options

- `KOKORO_ENABLED=true` — enable Kokoro-82M (falls back to OmniVoice if unavailable)
- `KOKORO_VOICE=af_heart` — voice name (e.g., `af_heart`, `af_bella`, `af_sarah`, `am_adam`, `am_michael`, `bf_emma`, `bf_isabella`, `bm_george`, `bm_lewis`)
- `KOKORO_LANG_CODE=a` — language code (`a`=American English, `b`=British English, `e`=Spanish, `f`=French, `h`=Hindi, `i`=Italian, `j`=Japanese, `p`=Portuguese, `z`=Mandarin)
- `KOKORO_SPEED=1.0` — speaking speed (0.5 = slow, 2.0 = fast)

Kokoro requires PyTorch. Install it separately based on your hardware:
- NVIDIA GPU: `pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128`
- Apple Silicon: `pip install torch torchaudio`
- CPU only: `pip install torch torchaudio`

Kokoro also needs `espeak-ng` for non-English languages:
- Windows: `choco install espeak-ng` or download from https://espeak.github.io/
- Linux: `sudo apt-get install espeak-ng`
- macOS: `brew install espeak-ng`

### OmniVoice options

- `OMNIVOICE_ENABLED=true` — enable OmniVoice (falls back to Kokoro if unavailable)
- `OMNIVOICE_REF_AUDIO` — path to a reference audio file for voice cloning (optional)
- `OMNIVOICE_REF_TEXT` — transcription of the reference audio (optional)
- `OMNIVOICE_DEVICE` — `cpu`, `cuda`, or `mps` (default: `cpu`)
- `OMNIVOICE_DTYPE` — `float32`, `float16`, or `bfloat16` (default: `float32`)

If neither Kokoro nor OmniVoice is available, 02 falls back to pyttsx3.

## Plugins

Files in `plugins/` are loaded at startup. Each plugin must expose a `tools()` function that returns a list of `Tool` objects. Broken plugins are logged and skipped. Only install plugins you trust. `plugins/word_count.py` is a working example.

## Tests

```bash
.venv\Scripts\python.exe -m pytest -q
```

The suite covers memory and facts, session scoping, note search, task lifecycle, interruption limits and resume, model-unavailable pause/retry, task status/stop/write-up/amend controls, confirmation denial, argument validation, result statuses, tool timeouts, sensitive-argument redaction, the repeat-call guard, agent event callbacks and cancellation, planner parsing, verifier statuses, orchestrator retries, cancellation and time budgets, background task checkpoints, budgets, resume and cancellation, routine scheduling including idle resets, quiet-hours windows, routine grace skips, agent-file parsing and background-tool restrictions, SSRF address checks, research planning/reporting, quote verification, hallucinated-quote omission, search-snippet exclusion, saved-page evidence, research task integration, Git checkpoints, coding proposal/approval gating, protected paths, syntax validation, and a real pytest run in a temporary workspace, approved-site browser policy including subdomains and redirects, sensitive form-field refusal, hidden confirmation values, desktop self-protection, app focus/close behavior, volume and brightness level/change/ask semantics, GPU metric parsing, hotkey parsing, hex theme validation, clipboard prompts, undo journal create/write/delete/move/settings restoration, env-file updates, the workspace path sandbox, OBS metadata, plugin loading, web HTML/RSS parsing, think-tag filtering, untrusted wrapping, prompt facts, and wake-word extraction.

## Packaging and release

Build the release executable with PyInstaller:

```bash
pip install -r requirements-dev.txt
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean --distpath dist\02 --workpath build\02 02.spec
```

Or use `build_release.ps1` (it runs tests, installs PyInstaller if missing, generates the icon, and builds):

```powershell
.\build_release.ps1
```

Output is in `dist\02/`, with `dist\02\02.exe` as the entrypoint. Models and voice files are not bundled; settings, database, logs, and plugins are stored in the user data directory (`%LOCALAPPDATA%\02` when frozen, otherwise `./data`).

Packaging files:
- `02.spec` — PyInstaller spec with version info and optional icon
- `resources/02-version.txt` — version resources
- `tools\make_icon.py` — generates `assets\02.ico` (gitignored)
- `build_release.ps1` — build script
- `installer\02.iss` — Inno Setup script (compile with `iscc` if available)

Recovery:
- Interrupted background tasks are marked interrupted on startup and resume automatically when 02 starts, including after a crash or unexpected close.
- Settings auto-start can register `02.exe --ui` in the Windows Run key so 02 starts with Windows.
- The global emergency-stop hotkey (`EMERGENCY_STOP_HOTKEY`, default `Ctrl+Alt+E`) stops the current agent run.

## Semantic memory (optional)

Set `SEMANTIC_MEMORY_ENABLED=true` to store remembered facts in a semantic index. When `chromadb` is installed, facts are stored in a local ChromaDB collection at `SEMANTIC_MEMORY_PATH`; otherwise 02 falls back to a SQLite vector store with a deterministic embedding function. The `semantic_search` tool searches stored facts by meaning rather than exact keywords. Set `SEMANTIC_MEMORY_TOP_K` to limit results.

## Phone dashboard (optional)

Set `PHONE_DASHBOARD_ENABLED=true` or run `02.exe --phone-dashboard` to start a local web dashboard. The pairing key is shown in the console and at `/pairing-key`. Clients log in with `/login` and receive an expiring bearer token. Login attempts are rate-limited per client IP. Plain HTTP is intended for local home networks only; use `PHONE_DASHBOARD_SSL_CERT` and `PHONE_DASHBOARD_SSL_KEY` for HTTPS, or access through an SSH tunnel. Do not expose the dashboard to the public internet.

Sign the binaries only if you share 02 with others. On managed machines, Device Guard or AppLocker may block the unsigned executable until it is signed or allowed.

## Environment limits

Windows Application Control blocks several downloaded DLLs on this machine:

- faster-whisper, ctranslate2, and PyAV fail with `WinError 4551`.
- Playwright's greenlet DLL fails the same way.
- PyInstaller's `pyinstaller.exe` (the build tool itself) may also be blocked by Windows Application Control/Device Guard on managed machines. If `pyinstaller.exe` or the built `02.exe` fails to run, this is why. Sign the executable with a code-signing certificate (see packaging section below) or add an exclusion in Windows Application Control.

The working substitutes are Vosk for speech recognition, plain HTTP for web reading/search, and the Chrome DevTools Protocol over installed Edge/Chrome for approved-site browser automation. Desktop control uses `psutil`, `ctypes`, and small Win32 calls; volume uses `pycaw`, and brightness uses WMI.

## Next steps

All master plan phases are complete. Optional future work includes a phone dashboard and ChromaDB semantic memory if recall quality becomes poor.

## Safety notes

- Never store passwords, API keys, or card numbers in notes or memory.
- Clipboard text can contain private information; review it before using the Clipboard helper.
- The emergency-stop hotkey stops the current agent run; it does not stop already-running voice input mid-utterance.
- Keep `BROWSER_ALLOWED_SITES` narrow; approved domains can contain sensitive sessions.
- Browser form filling never submits automatically and refuses sensitive fields, but still review every confirmation.
- Keep `workspace/` for file operations; do not widen the path sandbox casually.
- Dangerous capabilities should be CONFIRM or BLOCKED, never SAFE.
- Agent files under `agents/` and coding security controls are protected from the coding agent.
- `.env`, `data/`, and `workspace/` are gitignored.
