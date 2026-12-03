from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

PROTECTED_PARTS = {".git", "security", "undo", "agents"}
PROTECTED_FILES = {
    ".env",
    ".env.example",
    "config.py",
    "main.py",
    "tools/registry.py",
    "tools/files.py",
}
SELF_ROOT = Path(__file__).resolve().parent.parent
SELF_PROTECTED_PARTS = {
    "agent",
    "agents",
    "brain",
    "coding",
    "plugins",
    "research",
    "routines",
    "security",
    "tasks",
    "tools",
    "ui",
    "undo",
}
SKIP_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "data",
    "node_modules",
    "dist",
    "build",
}
TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".toml",
    ".txt",
    ".cfg",
    ".ini",
    ".yaml",
    ".yml",
    ".json",
}


def protective_path(relative: str, root: Path | None = None) -> bool:
    normalized = relative.replace("\\", "/").strip("/").lower()
    if normalized in PROTECTED_FILES:
        return True
    parts = set(normalized.split("/"))
    if parts & PROTECTED_PARTS:
        return True
    if root is not None:
        try:
            if Path(root).resolve() == SELF_ROOT:
                return bool(parts & SELF_PROTECTED_PARTS)
        except OSError:
            return True
    return False


def resolve_relative(root: Path, relative: str) -> tuple[Path, str]:
    cleaned = relative.strip().replace("\\", "/")
    if not cleaned:
        raise ValueError("path cannot be empty")
    candidate_path = Path(cleaned)
    if candidate_path.is_absolute():
        raise ValueError("path must be relative to the repository")
    root = root.resolve()
    candidate = (root / cleaned).resolve()
    if candidate == root or root not in candidate.parents:
        raise ValueError("path escapes the repository")
    normalized = candidate.relative_to(root).as_posix()
    if protective_path(normalized, root):
        raise ValueError(f"protected path cannot be edited: {normalized}")
    return candidate, normalized


@dataclass
class GitRepo:
    root: Path
    git: str = "git"

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        if shutil.which(self.git) is None:
            raise RuntimeError("git is not installed")
        result = self._git(["rev-parse", "--show-toplevel"], check=False)
        if result.returncode != 0:
            raise ValueError(f"Not a Git repository: {self.root}")
        top = Path(result.stdout.strip()).resolve()
        if top != self.root:
            raise ValueError(f"Repository root is {top}")

    def _git(
        self,
        args: list[str],
        env: dict[str, str] | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [self.git, *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        if check and result.returncode != 0:
            message = (result.stderr or result.stdout or "git failed").strip()
            raise RuntimeError(message)
        return result

    def head(self) -> str | None:
        result = self._git(["rev-parse", "--verify", "HEAD"], check=False)
        if result.returncode != 0:
            return None
        return result.stdout.strip() or None

    def status(self) -> str:
        return self._git(
            ["status", "--porcelain=v1", "--untracked-files=all"]
        ).stdout.strip()

    def fingerprint(self) -> str:
        payload = f"{self.head() or 'no-head'}\n{self.status()}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def checkpoint(self, label: str = "before coding change") -> dict[str, str]:
        head = self.head()
        temp_dir = Path(tempfile.mkdtemp(prefix="02-checkpoint-"))
        index_path = temp_dir / "index"
        env = os.environ.copy()
        env.update(
            {
                "GIT_INDEX_FILE": str(index_path),
                "GIT_AUTHOR_NAME": "02",
                "GIT_AUTHOR_EMAIL": "02@localhost",
                "GIT_COMMITTER_NAME": "02",
                "GIT_COMMITTER_EMAIL": "02@localhost",
            }
        )
        try:
            if head:
                self._git(["read-tree", head], env=env)
            else:
                self._git(["read-tree", "--empty"], env=env)
            self._git(["add", "-A"], env=env)
            tree = self._git(["write-tree"], env=env).stdout.strip()
            args = ["commit-tree", tree, "-m", f"02 checkpoint: {label}"]
            if head:
                args.extend(["-p", head])
            commit = self._git(args, env=env).stdout.strip()
            checkpoint_id = (
                datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                + "-"
                + uuid4().hex[:8]
            )
            ref = f"refs/02/checkpoints/{checkpoint_id}"
            self._git(["update-ref", ref, commit])
            return {
                "id": checkpoint_id,
                "ref": ref,
                "commit": commit,
                "head": head or "",
            }
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def diff(self, paths: list[str] | None = None) -> str:
        args = ["diff", "--no-ext-diff", "--"]
        args.extend(paths or ["."])
        return self._git(args, check=False).stdout

    def read_text(self, relative: str) -> str:
        path, _ = resolve_relative(self.root, relative)
        return path.read_text(encoding="utf-8", errors="replace")


@dataclass
class RepositoryFile:
    path: str
    text: str
    score: int


class RepositoryIndex:
    def __init__(self, repo: GitRepo) -> None:
        self.repo = repo

    def files(self) -> list[Path]:
        result = []
        for path in sorted(self.repo.root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(self.repo.root)
            if any(part in SKIP_DIRS for part in relative.parts):
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > 200_000:
                    continue
            except OSError:
                continue
            result.append(path)
        return result

    def relevant(self, query: str, limit: int = 6) -> list[RepositoryFile]:
        words = {
            word
            for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}", query.lower())
            if word
            not in {
                "the",
                "and",
                "for",
                "with",
                "this",
                "that",
                "from",
                "into",
                "please",
                "fix",
                "bug",
                "code",
            }
        }
        scored = []
        for path in self.files():
            relative = path.relative_to(self.repo.root).as_posix()
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            lowered = f"{relative.lower()}\n{text.lower()}"
            score = sum(lowered.count(word) for word in words)
            if path.name.lower() in {"readme.md", "pyproject.toml", "setup.py"}:
                score += 2
            if score or not words:
                scored.append(RepositoryFile(relative, text, score))
        scored.sort(key=lambda item: (item.score, item.path), reverse=True)
        return scored[: max(1, min(limit, 20))]

    def inspect(self, query: str, limit: int = 6) -> str:
        head = self.repo.head() or "no commits"
        branch = self.repo._git(
            ["branch", "--show-current"], check=False
        ).stdout.strip() or "(detached)"
        status = self.repo.status()
        lines = [
            f"Repository: {self.repo.root}",
            f"Branch: {branch}",
            f"HEAD: {head}",
            f"Status: {'clean' if not status else 'dirty'}",
        ]
        if status:
            lines.append(status[:2000])
        lines.append("")
        lines.append("Relevant files:")
        for item in self.relevant(query, limit):
            lines.append(f"- {item.path} ({len(item.text)} chars, score {item.score})")
        lines.append("")
        for item in self.relevant(query, limit):
            text = item.text
            if len(text) > 6000:
                text = text[:6000] + "\n...[truncated]"
            lines.append(f"### {item.path}")
            lines.append(text)
            lines.append("")
        return "\n".join(lines).strip()
