# Changelog

All notable changes to 02 are documented in this file.

## [1.0.0] - 2026-12-04

### Added
- **Phase 8**: Research agent with cited reports, quote verification, semantic memory (ChromaDB + SQLite fallback)
- **Phase 9**: Browser automation via Chrome DevTools Protocol (Edge/Chrome headless), approved-site allowlist, sensitive-field redaction; Desktop app control (open/focus/close, polite close, self-protection); Volume and brightness controls
- **Phase 9b**: Plugin loader (`plugins/`), optional OBS WebSocket control (scenes, stream, recording, mute)
- **Phase 10**: Command-center HUD (CPU/RAM/GPU gauges, transcript, task/routine panels); floating anime-style avatar with 11 states; system tray; global show/hide hotkey; clipboard helper (Translate/Summarise/Explain/Fix)
- **Phase 11**: Windows auto-start (`AUTO_START`), global emergency-stop hotkey (`EMERGENCY_STOP_HOTKEY`); plugin loader; plugin loader (`skills/`)
- **Phase 12**: Release packaging — PyInstaller spec (`02.spec`), icon generator (`tools/make_icon.py`), version resources (`resources/02-version.txt`), build script (`build_release.ps1`), Inno Setup installer (`installer/02.iss`)

### Changed
- `config.py`: Added `is_frozen()`, `app_root()`, `user_data_dir()`, `_resource_path()`, `diagnose_environment()`, `format_diagnostic_report()`; Added `semantic_memory_enabled`, `semantic_memory_path`, `semantic_memory_collection`, `semantic_memory_top_k`, `phone_dashboard_enabled`, `phone_dashboard_host`, `phone_dashboard_port`, `phone_dashboard_token_ttl`, `phone_dashboard_login_rate_limit`, `phone_dashboard_ssl_cert`, `phone_dashboard_ssl_key`, `avatar_enabled`, `avatar_hotkey` settings
- `main.py`: Added `--diagnose` flag, `--avatar` flag, fallback CLI mode when PySide6 unavailable
- `02.spec`: Added all Python packages, data files, requirements files, README, LICENSE to PyInstaller bundle
- `build_release.ps1`: Added code signing support (`-CodeSignCert`), unsigned build warning
- `installer/02.iss`: Updated to preserve user data during uninstall
- `tools/registry.py`: Added `safe_arguments()` method, `redact_arguments` field on `Tool`
- `brain/avatar.py`: Added `AvatarController` state machine with 11 states and animation map
- `ui/avatar.py`: Added `AvatarWindow` — frameless always-on-top avatar window with PNG asset loading and placeholder fallback
- `ui/hud.py`: Extended HUD with projects, agents, skills, approvals, budgets tables; avatar state colors for all 11 states; form fill and tool events update avatar state
- `ui/settings.py`: Added avatar enable toggle, avatar hotkey field, semantic memory enable toggle, phone dashboard settings
- `skills/`: New package with `Skill`, `SkillContext`, `SkillResult`, `SkillLoader`, and 11 built-in skills
- `org/`: New package with agent organization model (`AgentRole`, `AgentGoal`, `Project`, `OrgTask`, `TaskAssignment`, `Approval`, `Budget`, `ActivityEvent`)
- `org/manager.py`: `OrgManager` for agent, project, task, approval, budget, and activity management
- `org/adapter.py`: `AgentAdapter` interface with `OllamaAdapter` and `ExternalAdapter` implementations
- `governance/`: `PolicyEngine` for allowlist enforcement, `BudgetEnforcer` for per-agent resource budgets
- `heartbeat/monitor.py`: `HeartbeatMonitor` with startup/scheduled/interval/idle/file_change/task_completed/task_failed/manual triggers
- `tests/`: Added `test_frozen_paths.py`, `test_reliability.py`, `test_skills.py`, `test_org.py`, `tests/test_governance.py`, `tests/test_heartbeat.py`

### Fixed
- `main.py`: Fixed `build_agent()` to not pass `tools` argument to `Orchestrator` constructor
- `main.py`: Added `--diagnose` flag (runs before Ollama check), `--avatar` flag included in UI launch condition
- `config.py`: Fixed `_env_path()` to use `app_root()` instead of `ROOT` so frozen-mode paths resolve correctly
- `02.spec`: Added all Python packages, data files, requirements files, README, LICENSE to PyInstaller bundle
- `build_release.ps1`: Added code signing support (`-CodeSignCert`), unsigned build warning
- `installer/02.iss`: Updated to preserve user data during uninstall

### Safety
- All tool calls go through `ToolRegistry.execute_result()` with permission checking (SAFE/CONFIRM/BLOCKED)
- Argument redaction (`redact_arguments`) hides sensitive fields in logs and confirmation prompts
- Workspace sandbox for file operations
- No arbitrary shell or code execution
- Confirmation required for dangerous operations
- Browser forms never submit automatically

### Known Limitations
- Unsigned executable may be blocked by Windows Application Control/AppLocker/Device Guard on managed machines
- OBS control requires OBS WebSocket server to be running separately with password configured
- Semantic memory requires `chromadb` package (falls back to SQLite WMI-based fallback)
- Voice recognition requires Vosk model download via `python -m voice.setup`
- Playwright is not available (blocked by Application Control); browser automation uses CDP instead

---

## [0.9.0] - Pre-1.0 Development

Initial development phases 1–8 covering core brain, safety work, Phase 4 UI, Phase 6 agent engine, Phase 7 background tasks, Phase 8 research and coding agents.

---

[1.0.0]: https://github.com/manojkumar20081604-lang/02-/releases/tag/v1.0.0
