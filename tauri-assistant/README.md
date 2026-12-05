# Assistant — Tauri v2 backend scaffold

A minimal but complete Tauri v2 backend for an assistant state machine.

The Rust side owns the authoritative state. A single actor loop serializes transitions, publishes them on a `tokio::sync::broadcast` bus for backend consumers, and emits a Tauri event so the frontend can react.

No Node/npm is required: the UI is plain HTML/CSS/JS and uses Tauri's global API (`withGlobalTauri`).

## What is implemented

- `AssistantState` enum: `Idle`, `Listening`, `Thinking`, `Speaking`, `Interrupted`, `Working`
- Explicit transition policy, with same-state no-ops and invalid-transition errors
- `EventBus` wrapping `tokio::sync::broadcast`
- Actor-style engine loop over `tokio::sync::mpsc`
- Tauri commands:
  - `get_assistant_state`
  - `set_assistant_state`
  - `get_ollama_status` — local Ollama models via http://localhost:11434/api/tags
  - `get_docker_status` — running containers via `docker ps`
  - `get_github_summary` — local git status and workflow count
  - `request_assistant_action` — safe actions auto-execute; risky actions emit `action-confirmation-required`
- Tauri events:
  - `assistant-state-changed` — assistant state transitions
  - `system-metrics-updated` — 1-second hardware telemetry (CPU, RAM, GPU, VRAM, network, ping)
  - `action-confirmation-required` — risky action awaiting user confirmation
  - `action-completed` — safe action executed
- Dual-window frontend:
  - **Main window** — glassmorphism desktop interface with avatar, state badge, HUD cards per assistant state, and a transition log
  - **Notch window** — frameless, always-on-top ambient presence (click-through when collapsed, draggable handle, double-click to collapse/expand)
- Glassmorphism + Neumorphism styling (backdrop blur, translucent panels, soft embossed buttons)
- `StateManager` bridge connecting both surfaces to `AssistantState` via the `assistant-state-changed` Tauri event and `get_assistant_state`/`set_assistant_state` commands
- State-specific coloured glows on the avatar (idle, listening, thinking, speaking, working, interrupted)
- Interactive HUD cards that request transitions from the Rust backend
- Unit tests for transitions, the bus, and the engine loop

## Directory structure

```text
tauri-assistant/
├── README.md
├── .gitignore
├── ui/
│   ├── assets/
│   │   └── README.md        # place your avatar image here as avatar.png
│   ├── hud-cards.js
│   ├── index.html
│   ├── main.js
│   ├── notch.css
│   ├── notch.html
│   ├── notch.js
│   ├── state-manager.js
│   └── styles.css
└── src-tauri/
    ├── Cargo.toml
    ├── build.rs
    ├── tauri.conf.json
    ├── capabilities/
    │   └── default.json
    ├── icons/
    │   ├── icon.ico
    │   └── icon.png
    └── src/
        ├── main.rs
        ├── lib.rs
        └── assistant/
            ├── mod.rs
            ├── state.rs
            ├── bus.rs
            ├── engine.rs
            └── commands.rs
```

## How it works

```text
frontend button / voice loop / background task
                  │
                  ▼
        EngineHandle::transition()
                  │  mpsc command
                  ▼
          engine actor loop
                  │
        validate transition
                  │
        update authoritative state
                  │
        ┌─────────┴──────────┐
        ▼                    ▼
  broadcast::Sender     Tauri event
  (Rust subscribers)    (webview listeners)
```

Why an actor loop instead of a mutex around state:

- one writer, so transition ordering is deterministic;
- `mpsc` provides backpressure;
- voice, tray, and task modules can share a cloned `EngineHandle`;
- the loop is the natural place to add logging, persistence, and policy hooks later.

The frontend listens to `assistant-state-changed`, but the Rust state remains authoritative. On startup the frontend calls `get_assistant_state` once, then applies events.

## Build prerequisites

1. **Rust 1.92 or newer** (required by the current Tauri 2.13 release):

   ```powershell
   winget install Rustlang.Rustup
   rustup default stable
   rustc --version
   cargo --version
   ```

   If Rust is already installed, run `rustup update stable` first.

2. **Windows C++ build tools, Windows SDK, and WebView2**:
   - Visual Studio 2022 Build Tools with the “Desktop development with C++” workload;
   - Windows 10/11 SDK;
   - WebView2 Runtime (usually already present on Windows 10/11).

   Install the build tools from an elevated PowerShell:

   ```powershell
   winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
   ```

   If Visual Studio is already installed, add the same workload through the Visual Studio Installer instead.

3. **Tauri CLI v2**:

   ```powershell
   cargo install tauri-cli --version "^2" --locked
   cargo tauri --version
   ```

## Run

From the Tauri crate directory:

```powershell
cd tauri-assistant\src-tauri
cargo tauri dev
```

The first run downloads and compiles the Tauri dependency tree, so it can take several minutes.

## Test the Rust logic

```powershell
cd tauri-assistant\src-tauri
cargo test
```

The tests cover:

- valid and invalid state transitions;
- same-state no-op;
- broadcast delivery to multiple subscribers;
- engine ordering and emitted events.

## Build a release binary

```powershell
cd tauri-assistant\src-tauri
cargo tauri build
```

Bundling is currently disabled (`bundle.active = false`), so this produces the executable without installers.

The scaffold includes a valid placeholder icon pair:

- `src-tauri/icons/icon.ico` is required by `tauri-build` on Windows;
- `src-tauri/icons/icon.png` is used by Tauri's non-Windows icon codegen.

Replace both before shipping. To produce installers:

1. Provide a 1024×1024 PNG source icon.
2. Generate Tauri's icon set (this overwrites the placeholder icons):

   ```powershell
   cargo tauri icon path\to\icon.png
   ```

3. Add any generated platform assets you need (for example the `.icns` file on macOS) to `bundle.icon` in `tauri.conf.json`.
4. Set `"active": true` in the `bundle` section of `tauri.conf.json`.
5. Run `cargo tauri build` again.

## Extending the backend

A voice loop or background task can clone the managed handle:

```rust
let engine = app.state::<EngineHandle>().inner().clone();

engine.transition(AssistantState::Listening, "wake-word").await?;
engine.transition(AssistantState::Thinking, "end-of-speech").await?;
engine.transition(AssistantState::Speaking, "tts-start").await?;
engine.transition(AssistantState::Idle, "playback-complete").await?;
```

A backend subscriber can consume the broadcast bus directly:

```rust
let mut transitions = engine.subscribe();

while let Ok(event) = transitions.recv().await {
    // Persist, log, forward to a local WebSocket, etc.
}
```

Slow subscribers receive `RecvError::Lagged(n)`; re-read `engine.current()` to resynchronize.

## Telemetry and service commands

### System metrics (1-second loop)

A background telemetry loop collects hardware and network metrics every second
and emits them as a `system-metrics-updated` Tauri event:

- CPU load %
- RAM used/total (GB)
- NVIDIA GPU utilization % and VRAM used/total (GB) via `nvidia-smi` CLI (graceful fallback to `None`)
- Network RX/TX bytes per second
- ICMP ping to 1.1.1.1 (ms)

Requires the `sysinfo` and `reqwest` crates (both in `Cargo.toml`).

### Local service status

Read-only Tauri commands for checking local services:

- `get_ollama_status` — queries http://localhost:11434/api/tags for active models; returns `Offline` if unreachable
- `get_docker_status` — runs `docker ps --format "{{.Names}}"`; returns `Offline` if `docker` is missing or the daemon isn't running
- `get_github_summary` — local git branch, dirty status, recent commit count, and (if `gh` is authenticated) workflow run count

### Action guardrail

`request_assistant_action(action)` classifies actions as safe or risky:

- **Safe** (`launch_steam`, `open_terminal`, `open_editor`, `query_status`, `ping`) — auto-executed via `std::process::Command`, then emits `action-completed`
- **Risky** (anything containing `stop`, `kill`, `rm`, `delete`, `destroy`, etc.) — emits `action-confirmation-required` with the action and reason, awaiting user confirmation

## Transition policy

| From \ To | Idle | Listening | Thinking | Speaking | Interrupted | Working |
|---|---|---|---|---|---|---|
| **Idle** | no-op | yes | yes | — | — | yes |
| **Listening** | yes | no-op | yes | — | yes | — |
| **Thinking** | yes | yes | no-op | yes | yes | yes |
| **Speaking** | yes | yes | — | no-op | yes | — |
| **Interrupted** | yes | yes | yes | — | no-op | — |
| **Working** | yes | yes | yes | yes | yes | no-op |

## Notes and verification

- This scaffold targets Tauri v2.13 and its Rust 1.92 MSRV. `tauri 2.13.0` and `wry 0.58.2` both declare `rust-version = "1.92"`, so a 1.92.0 toolchain is the minimum that works.
- `src-tauri/Cargo.lock` is included and resolves the full graph (407 packages, `tauri 2.13.0`, `wry 0.58.2`, `tokio 1.54.1`). `cargo metadata --locked` and `cargo fetch` both succeed, so every crate name, version requirement, and the lockfile are valid. No locked dependency requires a Rust version newer than 1.92 (checked against the crates.io index).
- **It has not been compiled on this machine.** There is no Visual Studio C++ build tools/linker here, and Windows Smart App Control blocks locally produced unsigned executables (a compiled probe was rejected), so `cargo test` and `cargo tauri dev` cannot run locally. Use the CI workflow below or a normal development machine.
- Static checks that did run: all seven Rust files parse under `rustfmt` 1.11 (syntax only, no type-checking), both JSON files parse, `ui/main.js` parses as an ES module, the Rust and JavaScript state names/event name are consistent, the `.ico`/`.png` icons load as valid 256×256 images, and `.github/workflows/tauri-assistant.yml` parses as YAML.
- `.github/workflows/tauri-assistant.yml` runs on `windows-latest` with Rust 1.92.0 and executes `cargo metadata --locked`, `cargo test --locked --all-targets`, and `cargo build --locked`. It starts once the repository is pushed with the workflow and `tauri-assistant/` included.
- `productName` and the `com.example.assistant` identifier are placeholders; change them before release.
- `app.security.csp` is `null` to keep the demo frictionless. Before shipping, set a restrictive CSP and verify the Tauri IPC origins (`ipc:`, `http://ipc.localhost`).
- The capability file grants `core:default` (which includes the core event permissions) to the `main` window.
