import argparse
import logging
import sys

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from agent.orchestrator import Orchestrator
from agents.loader import load_agent
from brain import llm
from brain.memory import Memory
from brain.semantic_memory import SemanticMemory
from coding.agent import CodingService
from coding.tools import coding_tools
from config import settings
from tools.memory import memory_tools
from tools.browser import browser_tools
from tools.desktop import desktop_tools
from tools.files import file_tools, undo_tools
from tools.media import media_tools
from tools.notes import note_tools
from tools.obs import obs_tools
from tools.plugins import load_plugins
from tools.registry import Permission, Tool, ToolRegistry
from tools.system import system_tools
from tools.web import web_tools
from undo.journal import UndoJournal
from phone.dashboard import PhoneDashboard
from routines.tools import routine_tools

console = Console()


def cli_confirm(prompt: str) -> bool:
    answer = Prompt.ask(f"[yellow]{prompt}[/yellow]", choices=["y", "n"], default="n")
    return answer == "y"


def build_agent(confirmer=cli_confirm) -> tuple[Orchestrator, Memory]:
    memory = Memory(settings.db_path)
    memory.init()
    journal = UndoJournal(settings.db_path)
    journal.init()
    interrupted = memory.mark_interrupted_tasks()
    if interrupted:
        logging.getLogger(__name__).warning(
            "marked %s interrupted background task(s)", interrupted
        )

    coder_instructions = ""
    try:
        coder_instructions = load_agent("coder").instructions
    except (OSError, ValueError) as exc:
        logging.getLogger(__name__).warning("coder agent file unavailable: %s", exc)
    coding_service = CodingService(
        settings.coding_dir,
        instructions=coder_instructions,
    )

    registry = ToolRegistry(
        tools=[
            *system_tools(),
            *browser_tools(),
            *desktop_tools(),
            *media_tools(),
            *note_tools(memory),
            *file_tools(journal),
            *undo_tools(journal),
            *web_tools(),
            *obs_tools(),
            *routine_tools(memory),
            *coding_tools(coding_service),
        ],
        confirmer=confirmer,
        log_action=memory.log_action,
    )
    if settings.semantic_memory_enabled:
        try:
            semantic_memory = SemanticMemory(
                settings.semantic_memory_path,
                settings.semantic_memory_collection,
            )
            object.__setattr__(memory, "semantic_memory", semantic_memory)
        except Exception:
            logging.getLogger(__name__).exception(
                "Semantic memory initialization failed; continuing without it"
            )

    for tool in memory_tools(memory):
        registry.register(tool)

    loaded = load_plugins(registry, settings.plugins_dir)
    if loaded:
        logging.getLogger(__name__).info("plugins loaded: %s", ", ".join(loaded))

    return Orchestrator(
        memory=memory,
        registry=registry,
    ), memory


def run_cli(agent: Orchestrator, session: str, voice: bool) -> None:
    console.print(
        Panel.fit(
            f"{settings.assistant_name} online. Model: {settings.model}\nType 'exit' to quit.",
            title=settings.assistant_name,
            border_style="cyan",
        )
    )

    listen = None
    speak = None
    if voice:
        if not settings.vosk_model_dir.is_dir():
            console.print(f"[red]Voice model missing:[/red] {settings.vosk_model_dir}")
            console.print("Run: .venv\\Scripts\\python.exe -m voice.setup")
            voice = False
        else:
            try:
                from voice.listen import listen
                from voice.speak import speak
            except Exception as exc:
                console.print(f"[red]Voice mode unavailable:[/red] {exc}")
                voice = False

    while True:
        try:
            if voice and listen:
                if settings.wake_required:
                    console.print(
                        f"[dim]Listening for '{settings.wake_word}'...[/dim]"
                    )
                else:
                    console.print("[dim]Listening...[/dim]")
                try:
                    user_text = listen()
                except Exception as exc:
                    console.print(f"[red]Voice input failed:[/red] {exc}")
                    voice = False
                    continue
                if not user_text.strip():
                    continue
                console.print(f"[bold cyan]You:[/bold cyan] {user_text}")
            else:
                user_text = Prompt.ask("[bold cyan]You[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Bye.[/dim]")
            break

        if user_text.strip().lower() in {"exit", "quit"}:
            break
        if not user_text.strip():
            continue

        console.print("[dim]Thinking...[/dim]")
        try:
            reply = agent.run(user_text, session=session)
        except KeyboardInterrupt:
            console.print("\n[yellow]Stopped.[/yellow]")
            continue
        except Exception as exc:
            console.print(f"[red]Error:[/red] {exc}")
            continue

        console.print(Panel(reply, title=settings.assistant_name, border_style="cyan"))

        if voice and speak:
            try:
                speak(reply)
            except Exception as exc:
                console.print(f"[red]Speech failed:[/red] {exc}")


def setup_logging() -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    log_file = settings.data_dir / "02.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(
        isinstance(h, logging.FileHandler) and getattr(h, "baseFilename", "") == str(log_file)
        for h in root.handlers
    ):
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    if not any(
        isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stdout
        for h in root.handlers
    ):
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(fmt)
        root.addHandler(stream_handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def handle_exception(exc_type, exc_value, exc_tb):
        logging.getLogger(__name__).exception(
            "Uncaught exception", exc_info=(exc_type, exc_value, exc_tb)
        )
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = handle_exception


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"{settings.assistant_name} local desktop assistant"
    )
    parser.add_argument("--session", default="cli", help="conversation session name")
    parser.add_argument("--voice", action="store_true", help="enable microphone and speech")
    parser.add_argument("--ui", action="store_true", help="launch the desktop window")
    parser.add_argument("--pet", action="store_true", help="launch the floating desktop pet")
    parser.add_argument("--hud", action="store_true", help="show the command center HUD")
    parser.add_argument(
        "--phone-dashboard", action="store_true", help="start the phone dashboard server"
    )
    parser.add_argument("--avatar", action="store_true", help="show the avatar window")
    parser.add_argument(
        "--diagnose", action="store_true", help="run diagnostic checks and exit"
    )
    parser.add_argument("--clear", action="store_true", help="clear session history first")
    args = parser.parse_args()

    setup_logging()

    if args.diagnose:
        from config import diagnose_environment, format_diagnostic_report

        findings = diagnose_environment()
        console.print(format_diagnostic_report(findings))
        sys.exit(0)

    online, models = llm.health()
    if not online:
        console.print(f"[red]Ollama offline:[/red] {models[0] if models else 'unknown error'}")
        console.print("Start Ollama, then try again.")
        sys.exit(1)

    console.print(f"[green]Ollama online.[/green] Model: [bold]{settings.model}[/bold]")
    if settings.model not in models:
        console.print(
            f"[yellow]Model '{settings.model}' is not pulled yet. "
            f"Run: ollama pull {settings.model}[/yellow]"
        )

    agent, memory = build_agent()

    dashboard = None
    if settings.phone_dashboard_enabled or args.phone_dashboard:
        try:
            dashboard = PhoneDashboard(
                agent,
                memory,
                host=settings.phone_dashboard_host,
                port=settings.phone_dashboard_port,
                token_ttl_seconds=settings.phone_dashboard_token_ttl,
                login_rate_limit=settings.phone_dashboard_login_rate_limit,
                ssl_cert=settings.phone_dashboard_ssl_cert,
                ssl_key=settings.phone_dashboard_ssl_key,
            )
            dashboard.start()
            console.print(
                f"[green]Phone dashboard pairing key:[/green] {dashboard.pairing_key}"
            )
        except Exception:
            logging.getLogger(__name__).exception("Phone dashboard failed to start")

    if args.clear:
        memory.clear_session(args.session)

    if args.ui or args.pet or args.hud or args.avatar:
        try:
            from ui.window import run_ui
        except ImportError as exc:
            console.print(f"[red]UI unavailable:[/red] {exc}")
            console.print(
                "[yellow]Falling back to CLI mode.[/yellow] Install PySide6 "
                "for the desktop UI."
            )
            run_cli(agent, args.session, args.voice)
        else:
            run_ui(agent, pet=args.pet, hud=args.hud, avatar=args.avatar, dashboard=dashboard)
    else:
        run_cli(agent, args.session, args.voice)


if __name__ == "__main__":
    main()
