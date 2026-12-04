# 02 Changelog

## [1.0.0] - 2026-12-04

### Added
- Phase 9: Browser automation via Chrome DevTools Protocol (Edge/Chrome headless)
  - Approved-site allowlist enforcement
  - Page navigation and text extraction
  - Form filling with sensitive field detection (passwords, tokens, CVV, CAPTCHA, etc.)
  - Form fields are not submitted automatically
- Phase 9b: Desktop app control
  - Open, focus, and close Windows applications
  - Three independent self-protection checks (process tree, entrypoint, executable)
  - Polite WM_CLOSE messaging (no force-kill)
  - Volume and brightness controls with exact-level and relative-step semantics
- Phase 10: HUD and avatar states
  - Command-center HUD with CPU/RAM/GPU gauges, transcript log, task/routine panels
  - Floating always-on-top avatar with idle/listening/thinking/speaking states
  - System tray, global show/hide hotkey, theme color, reduced-motion option
  - Clipboard helper (Translate/Summarise/Explain/Fix)
- Phase 11: Plugins and extras
  - Windows auto-start via `AUTO_START` (toggle in Settings)
  - Global emergency-stop hotkey (`EMERGENCY_STOP_HOTKEY`, default `Ctrl+Alt+E`)
  - Optional semantic memory with ChromaDB or SQLite fallback
  - Optional phone dashboard with pairing key, rate-limited login, expiring bearer tokens
  - Release packaging: PyInstaller spec, icon generator, version resources, build script, Inno Setup installer
- Phase 12: Release packaging
  - `02.spec` PyInstaller spec with version info and optional icon
  - `build_release.ps1` build script (runs tests, builds executable)
  - `installer/02.iss` Inno Setup installer script
  - `tools/make_icon.py` PNG icon generator
  - `--diagnose` CLI flag for system diagnostics
  - Fallback CLI mode when PySide6 is unavailable
  - Frozen-mode path resolution using `sys.executable` and `sys._MEIPASS`
  - User data stored in `%LOCALAPPDATA%\02` when frozen

### Changed
- `config.py`: Added `is_frozen()`, `app_root()`, `user_data_dir()`, `_resource_path()`, `diagnose_environment()`, `format_diagnostic_report()`
- `config.py`: Added `semantic_memory_enabled`, `semantic_memory_path`, `semantic_memory_collection`, `semantic_memory_top_k`, `phone_dashboard_enabled`, `phone_dashboard_host`, `phone_dashboard_port`, `phone_dashboard_token_ttl`, `phone_dashboard_login_rate_limit`, `phone_dashboard_ssl_cert`, `phone_dashboard_ssl_key`, `avatar_enabled`, `avatar_hotkey` settings
- `main.py`: Added `--diagnose` flag, fallback to CLI mode when UI unavailable, startup diagnostics
- `tools/registry.py`: Added `safe_arguments()` method, `redact_arguments` field on `Tool`
- `brain/avatar.py`: Added `AvatarController` state machine with 11 states and animation map
- `ui/avatar.py`: Added `AvatarWindow` - frameless always-on-top avatar window with PNG asset loading and placeholder fallback
- `ui/hud.py`: Extended with tasks, routines, projects, agents, skills, approvals, and budgets tables
- `ui/settings.py`: Added avatar enable toggle, avatar hotkey field, semantic memory enable toggle, phone dashboard settings
- `skills/`: New package with `Skill`, `SkillContext`, `SkillResult`, `SkillLoader`, and 11 built-in skills
- `org/`: New package with agent organization model (`AgentRole`, `AgentGoal`, `Project`, `OrgTask`, `TaskAssignment`, `Approval`, `Budget`, `ActivityEvent`)
- `org/manager.py`: `OrgManager` for agent, project, task, approval, budget, and activity management
- `org/adapter.py`: `AgentAdapter` interface with `OllamaAdapter` and `ExternalAdapter` implementations
- `governance/`: `PolicyEngine` for allowlist enforcement, `BudgetEnforcer` for per-agent resource budgets
- `heartbeat/monitor.py`: `HeartbeatMonitor` with startup/scheduled/interval/idle/file_change/task_completed/task_failed/manual triggers
- `tests/`: Added `test_frozen_paths.py`, `test_reliability.py`, `test_skills.py`, `test_org.py`, tests/test_governance.py`, tests/test_heartbeat.py`

### Fixed
- `main.py`: Fixed `build_agent()` to not pass `tools` argument to `Orchestrator` constructor
- `main.py`: Added `--diagnose` flag and `--avatar` flag
- `config.py`: Added diagnostic functions for frozen-mode environment checking
- `02.spec`: Added all required packages and data files for PyInstaller build
- `build_release.ps1`: Added code signing support and unsigned build warnings
- `installer/02.iss`: Updated to preserve user data during uninstall

### Safety
- All tool calls go through `ToolRegistry.execute_result()` with permission checking (SAFE/CONFIRM/BLOCKED)
- Argument redaction for sensitive fields
- Workspace sandbox for file operations
- No arbitrary shell or code execution
- Confirmation required for dangerous operations
- Browser forms never submit automatically

### Known Limitations
- Unsigned executable may be blocked by Windows Application Control/AppLocker/Device Guard on managed machines
- OBS control requires OBS WebSocket server to be running separately
- Playwright is not available (blocked by Application Control); browser automation uses CDP instead
- Semantic memory requires `chromadb` package (falls back to SQLite WMI-based fallback)
- Voice recognition requires Vosk model download via `python -m voice.setup`
