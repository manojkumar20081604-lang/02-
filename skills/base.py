from __future__ import annotations

import importlib.util
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

INTENSITY_MODES = ("lite", "full", "ultra")
SAFETY_LEVELS = ("safe", "confirm", "blocked")


@dataclass
class SkillContext:
    """Context passed to a skill at run time.

    Skill logic is host-agnostic: it receives callable tools, a memory handle,
    and an output callback rather than direct access to 02 internals. Hosts
    (CLI, PySide6, phone dashboard) populate these with their own adapters.
    """

    request: str
    intensity: str = "lite"
    tools: dict[str, Callable[..., Any]] = field(default_factory=dict)
    memory: Any = None
    output_callback: Callable[[str], None] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillResult:
    success: bool
    output: str
    error: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class Skill:
    id: str
    name: str
    description: str
    safety_level: str = "safe"
    allowed_tools: list[str] = field(default_factory=list)
    instructions: str = ""
    intensity_mode: str = "lite"
    category: str = "general"
    redact_arguments: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.safety_level not in SAFETY_LEVELS:
            raise ValueError(f"invalid safety_level: {self.safety_level}")
        if self.intensity_mode not in INTENSITY_MODES:
            raise ValueError(f"invalid intensity_mode: {self.intensity_mode}")

    def run(self, context: SkillContext) -> SkillResult:
        """Execute the skill. Subclasses must override."""
        raise NotImplementedError

    def definition(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "safety_level": self.safety_level,
            "allowed_tools": list(self.allowed_tools),
            "intensity_mode": self.intensity_mode,
            "category": self.category,
            "instructions": self.instructions,
        }


class SkillLoader:
    """Loads skill modules from a directory.

    Each skill is a .py file exposing either a module-level ``SKILL`` instance
    or a ``run(context) -> SkillResult`` function. The loader never executes
    arbitrary code beyond importing the module; broken plugins are skipped.
    """

    def __init__(self, skills_dir: Path | str) -> None:
        self.skills_dir = Path(skills_dir)
        self.skills: dict[str, Skill] = {}
        self.loaded: list[str] = []
        self.errors: list[str] = []

    def load(self) -> list[str]:
        self.skills = {}
        self.loaded = []
        self.errors = []
        if not self.skills_dir.is_dir():
            return self.loaded
        for path in sorted(self.skills_dir.glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
                skill = self._load_skill(path)
                if skill is not None:
                    self.skills[skill.id] = skill
                    self.loaded.append(skill.id)
            except Exception as exc:  # pragma: no cover - defensive
                logger.exception("failed to load skill %s", path.name)
                self.errors.append(f"{path.name}: {exc}")
        return self.loaded

    def _load_skill(self, path: Path) -> Skill | None:
        module_name = f"skill_{path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        skill = getattr(module, "SKILL", None)
        if skill is not None:
            if not isinstance(skill, Skill):
                raise ValueError("SKILL must be a Skill instance")
            return skill
        run_fn = getattr(module, "run", None)
        if run_fn is not None:
            return _FuncSkill(
                id=path.stem,
                name=path.stem.replace("_", " ").title(),
                description=f"Skill loaded from {path.name}",
                func=run_fn,
            )
        return None


def make_skill_result(success: bool, output: str = "", error: str | None = None, **metrics: Any) -> SkillResult:
    return SkillResult(success=success, output=output, error=error, metrics=dict(metrics))


class _FuncSkill(Skill):
    """Wraps a plain ``run(context) -> SkillResult`` function as a Skill."""

    def __init__(self, id: str, name: str, description: str, func: Callable[..., SkillResult]) -> None:
        super().__init__(
            id=id,
            name=name,
            description=description,
            safety_level="safe",
            allowed_tools=[],
            intensity_mode="lite",
            category="general",
        )
        self._func = func

    def run(self, context: SkillContext) -> SkillResult:
        return self._func(context)


def _noop(context: SkillContext) -> SkillResult:
    return make_skill_result(False, "", "skill not implemented")
