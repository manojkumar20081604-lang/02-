from __future__ import annotations

import ast
import difflib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from brain import llm
from brain.text import strip_think
from coding.repo import GitRepo, RepositoryIndex, resolve_relative
from config import settings
from security.untrusted import wrap_untrusted

logger = logging.getLogger(__name__)

ChatFunc = Callable[[list, list], Any]


@dataclass(frozen=True)
class CodeChange:
    path: str
    before: str
    content: str


@dataclass(frozen=True)
class CodeProposal:
    id: str
    repository: Path
    request: str
    summary: str
    changes: tuple[CodeChange, ...]
    diff: str
    checkpoint: dict[str, str]
    fingerprint: str
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


@dataclass(frozen=True)
class CodingResult:
    proposal_id: str
    status: str
    diff: str
    test_command: str
    test_output: str
    returncode: int | None
    checkpoint: dict[str, str]


class CodingService:
    def __init__(
        self,
        root: Path,
        instructions: str = "",
        chat: ChatFunc | None = None,
        test_timeout: int | None = None,
        test_command: list[str] | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.instructions = instructions.strip()
        self.chat = chat or llm.chat
        self.test_timeout = max(
            10,
            int(
                test_timeout
                if test_timeout is not None
                else settings.coding_test_timeout
            ),
        )
        self.test_command = test_command or [sys.executable, "-m", "pytest", "-q"]
        self.pending: dict[str, CodeProposal] = {}

    def resolve_repository(self, repository: str = ".") -> GitRepo:
        raw = (repository or ".").strip()
        candidate = Path(raw)
        if candidate.is_absolute():
            resolved = candidate.resolve()
        else:
            resolved = (self.root / candidate).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise ValueError("Repository is outside the coding folder")
        if not resolved.is_dir():
            raise ValueError(f"Repository not found: {resolved}")
        return GitRepo(resolved)

    def inspect(self, repository: str = ".", query: str = "", limit: int = 6) -> str:
        repo = self.resolve_repository(repository)
        return RepositoryIndex(repo).inspect(query, limit)

    def status(self, repository: str = ".") -> str:
        repo = self.resolve_repository(repository)
        index = RepositoryIndex(repo)
        head = repo.head() or "no commits"
        status = repo.status()
        return "\n".join(
            [
                f"Repository: {repo.root}",
                f"HEAD: {head}",
                f"Status: {'clean' if not status else 'dirty'}",
                status[:2000] if status else "",
                f"Indexed text files: {len(index.files())}",
            ]
        ).strip()

    def propose(self, request: str, repository: str = ".") -> CodeProposal:
        request = request.strip()
        if not request:
            raise ValueError("request cannot be empty")
        repo = self.resolve_repository(repository)
        index = RepositoryIndex(repo)
        inspection = index.inspect(request, 6)
        messages = [
            {
                "role": "system",
                "content": (
                    "You are 02's coding agent for Python repositories. "
                    "Return only JSON in the form "
                    '{"summary": "...", "changes": [{"path": "...", '
                    '"content": "..."}]}. Paths must be relative and content is '
                    "the complete new file. Do not edit security controls, "
                    "configuration, the permission registry, undo code, or agent "
                    "files. Keep the change as small as possible. "
                    + self.instructions
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Request: {request}\n\n"
                    + wrap_untrusted("repository inspection", inspection)
                ),
            },
        ]
        try:
            response = self.chat(messages, [])
        except Exception as exc:
            raise RuntimeError(f"Coding planner failed: {exc}") from exc

        content = strip_think(getattr(response.message, "content", "") or "")
        data = _load_json(content)
        if not isinstance(data, dict):
            raise ValueError("Coding planner did not return JSON")
        raw_changes = data.get("changes")
        if not isinstance(raw_changes, list) or not raw_changes:
            raise ValueError("Coding planner returned no changes")
        summary = str(data.get("summary") or request).strip()

        changes: list[CodeChange] = []
        seen: set[str] = set()
        diff_parts: list[str] = []
        for item in raw_changes:
            if not isinstance(item, dict):
                raise ValueError("Each change must be an object")
            path_value = str(item.get("path") or "").strip()
            new_content = item.get("content")
            if not isinstance(new_content, str):
                raise ValueError("Each change needs string content")
            if len(new_content.encode("utf-8")) > 200_000:
                raise ValueError(f"Change is too large: {path_value}")
            target, relative = resolve_relative(repo.root, path_value)
            if relative in seen:
                raise ValueError(f"Duplicate change: {relative}")
            seen.add(relative)
            before = (
                target.read_text(encoding="utf-8", errors="replace")
                if target.is_file()
                else ""
            )
            if target.suffix.lower() == ".py":
                try:
                    ast.parse(new_content)
                except SyntaxError as exc:
                    raise ValueError(f"Invalid Python in {relative}: {exc}") from exc
            if before == new_content:
                continue
            diff_parts.append(
                "".join(
                    difflib.unified_diff(
                        before.splitlines(keepends=True),
                        new_content.splitlines(keepends=True),
                        fromfile=f"a/{relative}",
                        tofile=f"b/{relative}",
                    )
                )
            )
            changes.append(CodeChange(relative, before, new_content))
        if not changes:
            raise ValueError("Coding planner made no effective changes")

        proposal_id = uuid4().hex[:10]
        checkpoint = repo.checkpoint(f"before {proposal_id}")
        fingerprint = repo.fingerprint()
        proposal = CodeProposal(
            id=proposal_id,
            repository=repo.root,
            request=request,
            summary=summary,
            changes=tuple(changes),
            diff="\n".join(part for part in diff_parts if part),
            checkpoint=checkpoint,
            fingerprint=fingerprint,
        )
        self.pending[proposal_id] = proposal
        return proposal

    def confirmation_text(self, proposal_id: str) -> str:
        proposal = self._proposal(proposal_id)
        return (
            f"Apply coding proposal {proposal.id} to {proposal.repository}?\n\n"
            f"{proposal.summary}\n\n{proposal.diff}\n\n"
            f"Tests: {' '.join(self.test_command)}"
        )

    def apply(self, proposal_id: str) -> CodingResult:
        proposal = self._proposal(proposal_id)
        repo = GitRepo(proposal.repository)
        if repo.fingerprint() != proposal.fingerprint:
            raise ValueError("Repository changed since the proposal; propose again")

        backups: dict[Path, str | None] = {}
        try:
            for change in proposal.changes:
                target, _ = resolve_relative(repo.root, change.path)
                backups[target] = (
                    target.read_text(encoding="utf-8", errors="replace")
                    if target.is_file()
                    else None
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(change.content, encoding="utf-8")
        except Exception:
            self._restore(backups)
            raise

        try:
            test_command, returncode, output = self._run_tests(repo.root)
        except Exception as exc:
            logger.exception("coding test runner failed")
            test_command = " ".join(self.test_command)
            returncode = None
            output = f"Test runner failed: {exc}"
        status = "passed" if returncode == 0 else "failed"
        self.pending.pop(proposal_id, None)
        return CodingResult(
            proposal_id=proposal.id,
            status=status,
            diff=proposal.diff,
            test_command=test_command,
            test_output=output,
            returncode=returncode,
            checkpoint=proposal.checkpoint,
        )

    def _proposal(self, proposal_id: str) -> CodeProposal:
        proposal = self.pending.get(proposal_id)
        if proposal is None:
            raise ValueError(f"Unknown or already applied proposal: {proposal_id}")
        return proposal

    @staticmethod
    def _restore(backups: dict[Path, str | None]) -> None:
        for path, text in backups.items():
            try:
                if text is None:
                    if path.exists():
                        path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
            except OSError:
                logger.exception("could not restore %s", path)

    def _run_tests(self, repo_root: Path) -> tuple[str, int | None, str]:
        with tempfile.TemporaryDirectory(prefix="02-coding-test-") as tmp:
            workspace = Path(tmp) / "repo"
            shutil.copytree(
                repo_root,
                workspace,
                ignore=shutil.ignore_patterns(
                    ".git",
                    ".venv",
                    "__pycache__",
                    ".pytest_cache",
                    "data",
                    "node_modules",
                    "dist",
                    "build",
                ),
            )
            env = os.environ.copy()
            env["PYTHONPATH"] = str(workspace)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env.pop("PYTEST_ADDOPTS", None)
            command_text = " ".join(self.test_command)
            try:
                completed = subprocess.run(
                    self.test_command,
                    cwd=workspace,
                    capture_output=True,
                    text=True,
                    timeout=self.test_timeout,
                    env=env,
                )
            except subprocess.TimeoutExpired as exc:
                output = (exc.stdout or exc.stderr or "") if exc else ""
                if isinstance(output, bytes):
                    output = output.decode("utf-8", errors="replace")
                return command_text, None, f"Tests timed out after {self.test_timeout}s.\n{output}"
            output = f"{completed.stdout}\n{completed.stderr}".strip()
            if len(output) > 8000:
                output = output[:8000] + "\n...[truncated]"
            return command_text, completed.returncode, output


def _load_json(text: str):
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = stripped.find(opener)
        end = stripped.rfind(closer)
        if start == -1 or end <= start:
            continue
        try:
            return json.loads(stripped[start : end + 1])
        except json.JSONDecodeError:
            continue
    return None
