import base64
from pathlib import Path

from config import ENV_PATH, settings
from security.untrusted import wrap_untrusted
from tools.registry import Permission, ResultStatus, Tool, ToolResult
from undo.journal import UndoJournal

MAX_UNDO_BYTES = 1_000_000


def _resolve(path: str) -> Path:
    root = settings.workspace_dir.resolve()
    candidate = (root / path).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("Path escapes the workspace")
    return candidate


def _relative(path: Path) -> str:
    return str(path.relative_to(settings.workspace_dir.resolve()))


def _mark_failed_entry(
    journal: UndoJournal | None, entry_id: int | None
) -> None:
    if journal is not None and entry_id is not None:
        journal.mark_undone(entry_id)


def list_workspace_files() -> str:
    root = settings.workspace_dir
    entries: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        entries.append(f"{_relative(path)} ({path.stat().st_size} bytes)")
        if len(entries) >= 200:
            entries.append("... list truncated")
            break
    return "\n".join(entries) if entries else "Workspace is empty."


def read_file(path: str) -> ToolResult:
    target = _resolve(path)
    if not target.is_file():
        raise FileNotFoundError(path)
    data = target.read_bytes()
    if len(data) > 64_000:
        raise ValueError("File is too large to read (limit 64 KB)")
    text = data.decode("utf-8", errors="replace")
    return ToolResult(
        ResultStatus.DONE,
        wrap_untrusted(f"workspace file {_relative(target)}", text),
    )


def write_file(
    path: str,
    content: str,
    journal: UndoJournal | None = None,
) -> ToolResult:
    target = _resolve(path)
    existed = target.is_file()
    before = target.read_bytes() if existed else None
    entry_id: int | None = None
    if journal is not None:
        if existed and len(before or b"") <= MAX_UNDO_BYTES:
            entry_id = journal.record("write", _relative(target), before=before)
        elif not existed and len(content.encode("utf-8")) <= MAX_UNDO_BYTES:
            entry_id = journal.record("create", _relative(target))

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    except Exception:
        _mark_failed_entry(journal, entry_id)
        raise

    if not target.is_file():
        _mark_failed_entry(journal, entry_id)
        return ToolResult(ResultStatus.FAILED, f"Could not verify {_relative(target)}.")
    return ToolResult(
        ResultStatus.DONE,
        f"Wrote {len(content)} characters to {_relative(target)}.",
    )


def delete_file(
    path: str,
    journal: UndoJournal | None = None,
) -> ToolResult:
    target = _resolve(path)
    if not target.is_file():
        raise FileNotFoundError(path)
    before = target.read_bytes()
    entry_id: int | None = None
    if journal is not None and len(before) <= MAX_UNDO_BYTES:
        entry_id = journal.record("delete", _relative(target), before=before)

    try:
        target.unlink()
    except Exception:
        _mark_failed_entry(journal, entry_id)
        raise

    if target.exists():
        _mark_failed_entry(journal, entry_id)
        return ToolResult(ResultStatus.FAILED, f"Could not delete {path}.")
    return ToolResult(ResultStatus.DONE, f"Deleted {path}.")


def move_file(
    source: str,
    destination: str,
    journal: UndoJournal | None = None,
) -> ToolResult:
    src = _resolve(source)
    dst = _resolve(destination)
    if not src.is_file():
        raise FileNotFoundError(source)
    if dst.exists():
        raise ValueError("Destination already exists")
    entry_id: int | None = None
    if journal is not None:
        entry_id = journal.record(
            "move",
            _relative(src),
            destination=_relative(dst),
        )

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
    except Exception:
        _mark_failed_entry(journal, entry_id)
        raise

    if not dst.is_file() or src.exists():
        _mark_failed_entry(journal, entry_id)
        return ToolResult(
            ResultStatus.FAILED,
            f"Could not verify move from {source} to {destination}.",
        )
    return ToolResult(
        ResultStatus.DONE,
        f"Moved {source} to {destination}.",
    )


def undo_last(journal: UndoJournal) -> ToolResult:
    entry = journal.last_pending()
    if entry is None:
        return ToolResult(ResultStatus.DONE, "Nothing to undo.")

    entry_id = int(entry["id"])
    action = str(entry["action"])
    source = str(entry["source"])
    destination = entry.get("destination")
    before = (
        base64.b64decode(str(entry["before"]))
        if entry.get("before") is not None
        else None
    )

    try:
        if action == "create":
            target = _resolve(source)
            if target.exists():
                target.unlink()
            if target.exists():
                return ToolResult(ResultStatus.FAILED, f"Could not undo {source}.")
        elif action in {"write", "delete"}:
            if before is None:
                return ToolResult(
                    ResultStatus.FAILED,
                    f"No saved content for {source}.",
                )
            target = _resolve(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before)
            if not target.is_file() or target.read_bytes() != before:
                return ToolResult(ResultStatus.FAILED, f"Could not restore {source}.")
        elif action == "move":
            if not destination:
                return ToolResult(ResultStatus.FAILED, "Move has no destination.")
            src = _resolve(source)
            dst = _resolve(str(destination))
            if not dst.is_file():
                return ToolResult(
                    ResultStatus.FAILED,
                    f"Moved file is missing: {destination}.",
                )
            if src.exists():
                return ToolResult(
                    ResultStatus.FAILED,
                    f"Cannot restore {source}; it already exists.",
                )
            dst.rename(src)
            if not src.is_file() or dst.exists():
                return ToolResult(ResultStatus.FAILED, f"Could not undo move of {source}.")
        elif action == "settings":
            if before is None:
                return ToolResult(ResultStatus.FAILED, "No saved settings content.")
            target = Path(source).resolve()
            if target != ENV_PATH.resolve():
                return ToolResult(
                    ResultStatus.FAILED,
                    "Only the assistant's .env file can be restored.",
                )
            target.write_bytes(before)
            if target.read_bytes() != before:
                return ToolResult(ResultStatus.FAILED, "Could not restore settings.")
        else:
            return ToolResult(ResultStatus.FAILED, f"Unknown undo action: {action}.")
    except Exception as exc:
        return ToolResult(ResultStatus.FAILED, f"Undo failed: {exc}")

    journal.mark_undone(entry_id)
    return ToolResult(ResultStatus.DONE, f"Undid {action} for {source}.")


def file_tools(journal: UndoJournal | None = None) -> list[Tool]:
    return [
        Tool(
            name="list_workspace_files",
            description="List files inside the assistant's workspace folder.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=list_workspace_files,
        ),
        Tool(
            name="read_file",
            description="Read a text file inside the workspace folder (max 64 KB).",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the workspace folder.",
                    }
                },
                "required": ["path"],
            },
            permission=Permission.SAFE,
            func=read_file,
        ),
        Tool(
            name="write_file",
            description="Create or overwrite a text file inside the workspace folder.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the workspace folder.",
                    },
                    "content": {"type": "string", "description": "The text to write."},
                },
                "required": ["path", "content"],
            },
            permission=Permission.CONFIRM,
            func=lambda path, content: write_file(path, content, journal),
        ),
        Tool(
            name="move_file",
            description="Move or rename a file inside the workspace folder.",
            parameters={
                "type": "object",
                "properties": {
                    "source": {
                        "type": "string",
                        "description": "Current file path relative to the workspace folder.",
                    },
                    "destination": {
                        "type": "string",
                        "description": "New file path relative to the workspace folder.",
                    },
                },
                "required": ["source", "destination"],
            },
            permission=Permission.CONFIRM,
            func=lambda source, destination: move_file(source, destination, journal),
        ),
        Tool(
            name="delete_file",
            description="Permanently delete a file inside the workspace folder.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path relative to the workspace folder.",
                    }
                },
                "required": ["path"],
            },
            permission=Permission.CONFIRM,
            func=lambda path: delete_file(path, journal),
        ),
    ]


def undo_tools(journal: UndoJournal) -> list[Tool]:
    return [
        Tool(
            name="undo_last",
            description="Undo the last workspace file or settings change made by 02.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=lambda: undo_last(journal),
        )
    ]
