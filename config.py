import importlib
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent


def is_frozen() -> bool:
    return getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")


def app_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return ROOT


def user_data_dir() -> Path:
    if is_frozen():
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home().resolve())))
        return base / "02"
    return app_root() / "data"


ENV_PATH = (user_data_dir() / ".env") if is_frozen() else (ROOT / ".env")
load_dotenv(ENV_PATH)


# ---------------------------------------------------------------------------
# Diagnostic helpers for frozen (PyInstaller) execution
# ---------------------------------------------------------------------------

def _resource_path(*parts: str) -> Path:
    """Return the absolute path to a bundled resource."""
    if is_frozen():
        base = Path(sys._MEIPASS)
    else:
        base = ROOT
    return base.joinpath(*parts)


def diagnose_environment() -> list[dict[str, str]]:
    """Run diagnostic checks and return a list of findings.

    Each finding is a dict with keys: ``check``, ``status`` (ok/warn/error),
    ``detail``. Callers can render this however they like (CLI, UI, log).
    """
    findings: list[dict[str, str]] = []

    # Python version
    findings.append(
        {
            "check": "python_version",
            "status": "ok",
            "detail": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        }
    )

    # Frozen vs dev mode
    findings.append(
        {
            "check": "frozen_mode",
            "status": "ok" if is_frozen() else "info",
            "detail": "frozen (PyInstaller)" if is_frozen() else "development mode",
        }
    )

    # Executable path
    findings.append(
        {
            "check": "executable",
            "status": "ok",
            "detail": str(sys.executable),
        }
    )

    # Application root
    try:
        root = app_root()
        findings.append(
            {
                "check": "app_root",
                "status": "ok",
                "detail": str(root),
            }
        )
    except Exception as exc:  # noqa: BLE001
        findings.append(
            {
                "check": "app_root",
                "status": "error",
                "detail": f"could not resolve: {exc}",
            }
        )

    # User data dir
    try:
        data_dir = user_data_dir()
        findings.append(
            {
                "check": "data_dir",
                "status": "ok",
                "detail": str(data_dir),
            }
        )
    except Exception as exc:  # noqa: BLE001
        findings.append(
            {
                "check": "data_dir",
                "status": "error",
                "detail": f"could not resolve: {exc}",
            }
        )

    # Key assets
    for asset_name in [
        "brain/agent.py",
        "brain/memory.py",
        "brain/org_db.py",
        "brain/semantic_memory.py",
        "brain/text.py",
        "config.py",
        "main.py",
        "tools/registry.py",
        "tools/files.py",
        "ui/window.py",
        "ui/hud.py",
        "ui/avatar.py",
        "browser/controller.py",
        "browser/service.py",
    ]:
        path = _resource_path(asset_name)
        try:
            exists = path.is_file()
            findings.append(
                {
                    "check": f"asset:{asset_name}",
                    "status": "ok" if exists else "error",
                    "detail": str(path) if exists else "missing",
                }
            )
        except Exception as exc:  # noqa: BLE001
            findings.append(
                {
                    "check": f"asset:{asset_name}",
                    "status": "error",
                    "detail": f"error checking: {exc}",
                }
            )

    # Ollama reachability
    try:
        import httpx

        host = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        try:
            resp = httpx.get(f"{host}/api/tags", timeout=2.0)
            if resp.status_code == 200:
                findings.append(
                    {
                        "check": "ollama",
                        "status": "ok",
                        "detail": f"reachable at {host}",
                    }
                )
            else:
                findings.append(
                    {
                        "check": "ollama",
                        "status": "warn",
                        "detail": f"unexpected status {resp.status_code} at {host}",
                    }
                )
        except Exception as exc:
            findings.append(
                {
                    "check": "ollama",
                    "status": "warn",
                    "detail": f"not reachable: {exc}",
                }
            )
    except Exception:
        findings.append(
            {
                "check": "ollama",
                "status": "warn",
                "detail": "httpx not available",
            }
        )

    # Required Python packages
    for pkg_name in ("pyautogui", "obsws_python", "httpx", "psutil", "pycaw", "pywin32", "websocket-client"):
        try:
            importlib.import_module(pkg_name)
            findings.append(
                {
                    "check": f"package:{pkg_name}",
                    "status": "ok",
                    "detail": "installed",
                }
            )
        except ImportError:
            findings.append(
                {
                    "check": f"package:{pkg_name}",
                    "status": "warn",
                    "detail": "not installed",
                }
            )

    return findings


def format_diagnostic_report(findings: list[dict[str, str]]) -> str:
    """Render diagnostic findings as a human-readable text report."""
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f"02 Diagnostic Report")
    lines.append(f"Generated: {datetime.now(timezone.utc).isoformat()}")
    lines.append("=" * 60)
    for finding in findings:
        status = finding["status"]
        detail = finding["detail"]
        check = finding["check"]
        status_marker = {
            "ok": "[OK]",
            "warn": "[WARN]",
            "error": "[ERROR]",
            "info": "[INFO]",
        }.get(status, "[?]")
        lines.append(f"  [{status_marker}] {check}: {detail}")
    lines.append("")
    lines.append("=" * 60)
    return "\n".join(lines)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_optional_int(name: str) -> int | None:
    value = os.getenv(name)
    if not value:
        return None
    return int(value)


def _env_path(name: str, default: Path) -> Path:
    raw = os.getenv(name)
    path = Path(raw) if raw else default
    if not path.is_absolute():
        path = app_root() / path
    return path


def _env_list(name: str) -> tuple[str, ...]:
    raw = os.getenv(name, "")
    return tuple(
        part.strip().lower().lstrip(".")
        for part in raw.split(",")
        if part.strip()
    )


def valid_hex_color(value: str) -> bool:
    cleaned = value.strip()
    if len(cleaned) not in {4, 7} or not cleaned.startswith("#"):
        return False
    return all(char in "0123456789abcdefABCDEF" for char in cleaned[1:])


def _env_color(name: str, default: str) -> str:
    raw = os.getenv(name, default).strip()
    return raw if valid_hex_color(raw) else default


_data_default = user_data_dir() if is_frozen() else ROOT / "data"
_workspace_default = user_data_dir() if is_frozen() else ROOT / "workspace"

def update_env_file(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pending = dict(updates)
    result: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            result.append(line)
            continue

        key = stripped.split("=", 1)[0].strip()
        if key in pending:
            result.append(f"{key}={pending.pop(key)}")
        else:
            result.append(line)

    for key, value in pending.items():
        result.append(f"{key}={value}")

    path.write_text("\n".join(result) + "\n", encoding="utf-8")


@dataclass(frozen=True)
class Settings:
    assistant_name: str = os.getenv("ASSISTANT_NAME", "02")
    model: str = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    ollama_host: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    owner_name: str = os.getenv("OWNER_NAME", "Lord Aizen")
    timezone: str = os.getenv("TIMEZONE", "Asia/Kolkata")
    data_dir: Path = _env_path("DATA_DIR", _data_default)
    workspace_dir: Path = _env_path("WORKSPACE_DIR", _workspace_default)
    plugins_dir: Path = _env_path("PLUGINS_DIR", app_root() / "plugins")
    agents_dir: Path = _env_path("AGENTS_DIR", app_root() / "agents")
    coding_dir: Path = _env_path("CODING_DIR", _workspace_default)
    research_dir: Path = _env_path("RESEARCH_DIR", _data_default / "research")
    browser_allowed_sites: tuple[str, ...] = _env_list("BROWSER_ALLOWED_SITES")
    browser_headless: bool = _env_bool("BROWSER_HEADLESS", True)
    browser_path: str = os.getenv("BROWSER_PATH", "").strip()
    theme_color: str = _env_color("THEME_COLOR", "#4da3ff")
    reduce_motion: bool = _env_bool("REDUCE_MOTION", False)
    hud_hotkey: str = os.getenv("HUD_HOTKEY", "Ctrl+Alt+H").strip() or "Ctrl+Alt+H"
    auto_start: bool = _env_bool("AUTO_START", False)
    emergency_stop_hotkey: str = os.getenv("EMERGENCY_STOP_HOTKEY", "Ctrl+Alt+E").strip() or "Ctrl+Alt+E"
    avatar_enabled: bool = _env_bool("AVATAR_ENABLED", False)
    avatar_hotkey: str = os.getenv("AVATAR_HOTKEY", "Ctrl+Alt+A").strip() or "Ctrl+Alt+A"
    max_steps: int = int(os.getenv("MAX_STEPS", "8"))
    planner_enabled: bool = _env_bool("PLANNER_ENABLED", True)
    max_plan_steps: int = int(os.getenv("MAX_PLAN_STEPS", "10"))
    max_step_attempts: int = int(os.getenv("MAX_STEP_ATTEMPTS", "3"))
    task_budget_minutes: int = int(os.getenv("TASK_BUDGET_MINUTES", "15"))
    coding_test_timeout: int = int(os.getenv("CODING_TEST_TIMEOUT", "120"))
    quiet_hours_enabled: bool = _env_bool("QUIET_HOURS_ENABLED", True)
    quiet_hours_start: str = os.getenv("QUIET_HOURS_START", "23:00")
    quiet_hours_end: str = os.getenv("QUIET_HOURS_END", "07:00")
    wake_word: str = os.getenv("WAKE_WORD", "02")
    wake_required: bool = _env_bool("WAKE_REQUIRED", True)
    vosk_model_dir: Path = _env_path(
        "VOSK_MODEL_DIR",
        _data_default / "models" / "vosk-model-small-en-us-0.15",
    )
    mic_device: int | None = _env_optional_int("MIC_DEVICE")
    obs_host: str = os.getenv("OBS_HOST", "127.0.0.1")
    obs_port: int = int(os.getenv("OBS_PORT", "4455"))
    obs_password: str = os.getenv("OBS_PASSWORD", "")
    semantic_memory_enabled: bool = _env_bool("SEMANTIC_MEMORY_ENABLED", False)
    semantic_memory_path: Path = _env_path(
        "SEMANTIC_MEMORY_PATH", _data_default / "semantic_memory"
    )
    semantic_memory_collection: str = (
        os.getenv("SEMANTIC_MEMORY_COLLECTION", "memory").strip() or "memory"
    )
    semantic_memory_top_k: int = int(os.getenv("SEMANTIC_MEMORY_TOP_K", "5"))
    phone_dashboard_enabled: bool = _env_bool("PHONE_DASHBOARD_ENABLED", False)
    phone_dashboard_host: str = (
        os.getenv("PHONE_DASHBOARD_HOST", "127.0.0.1").strip() or "127.0.0.1"
    )
    phone_dashboard_port: int = int(os.getenv("PHONE_DASHBOARD_PORT", "8765"))
    phone_dashboard_token_ttl: int = int(os.getenv("PHONE_DASHBOARD_TOKEN_TTL", "3600"))
    phone_dashboard_login_rate_limit: int = int(
        os.getenv("PHONE_DASHBOARD_LOGIN_RATE_LIMIT", "5")
    )
    phone_dashboard_ssl_cert: str = os.getenv("PHONE_DASHBOARD_SSL_CERT", "").strip()
    phone_dashboard_ssl_key: str = os.getenv("PHONE_DASHBOARD_SSL_KEY", "").strip()
    omnivoice_enabled: bool = _env_bool("OMNIVOICE_ENABLED", True)
    omnivoice_ref_audio: str = os.getenv("OMNIVOICE_REF_AUDIO", "").strip()
    omnivoice_ref_text: str = os.getenv("OMNIVOICE_REF_TEXT", "").strip()
    omnivoice_device: str = os.getenv("OMNIVOICE_DEVICE", "cpu").strip() or "cpu"
    omnivoice_dtype: str = os.getenv("OMNIVOICE_DTYPE", "float32").strip() or "float32"
    kokoro_enabled: bool = _env_bool("KOKORO_ENABLED", True)
    kokoro_voice: str = os.getenv("KOKORO_VOICE", "af_heart").strip() or "af_heart"
    kokoro_lang_code: str = os.getenv("KOKORO_LANG_CODE", "a").strip() or "a"
    kokoro_speed: float = float(os.getenv("KOKORO_SPEED", "1.0").strip() or "1.0")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "02.db"

    @property
    def screenshot_dir(self) -> Path:
        return self.data_dir / "screenshots"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.workspace_dir.mkdir(parents=True, exist_ok=True)
settings.plugins_dir.mkdir(parents=True, exist_ok=True)
settings.agents_dir.mkdir(parents=True, exist_ok=True)
settings.coding_dir.mkdir(parents=True, exist_ok=True)
settings.research_dir.mkdir(parents=True, exist_ok=True)
settings.semantic_memory_path.mkdir(parents=True, exist_ok=True)
settings.screenshot_dir.mkdir(parents=True, exist_ok=True)

legacy_db = settings.data_dir / "dexter.db"
if legacy_db.exists() and not settings.db_path.exists():
    legacy_db.replace(settings.db_path)
