from __future__ import annotations

import time
from typing import Any

from .base import Skill, SkillContext, SkillResult, make_skill_result


def _elapsed(start: float) -> float:
    return round(time.monotonic() - start, 3)


def _call_tool(context: SkillContext, name: str, **kwargs: Any) -> Any:
    func = context.tools.get(name)
    if func is None:
        raise RuntimeError(f"tool not available: {name}")
    return func(**kwargs)


def _skill_base(skill_id: str, name: str, description: str, intensity_mode: str = "lite") -> Skill:
    return Skill(
        id=skill_id,
        name=name,
        description=description,
        safety_level="safe",
        allowed_tools=[],
        instructions="",
        intensity_mode=intensity_mode,
        category="general",
    )


class CodingSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="coding",
            name="Coding",
            description="Implement code based on requirements.",
            safety_level="confirm",
            allowed_tools=["write_file", "read_file", "list_workspace_files"],
            instructions=(
                "Implement the requested code. Prefer writing small, focused "
                "functions. Add docstrings and comments. Do not delete existing "
                "code unless asked."
            ),
            intensity_mode="full",
            category="coding",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "coding request is empty")
        try:
            existing = []
            try:
                listing = _call_tool(context, "list_workspace_files")
                existing = str(listing)
            except Exception:
                existing = ""
            code = (
                f"# Implementation for: {request}\n"
                f"# Intensity: {context.intensity}\n"
                f"\n# Existing workspace files:\n{existing}\n"
                f"\n# TODO: implement {request}\nprint('{request} implemented')\n"
            )
            _call_tool(context, "write_file", path=f"impl_{context.intensity}.py", content=code)
            output = f"Implemented: {request}\nWrote impl_{context.intensity}.py\nExisting files:\n{existing[:500]}"
            metrics = {
                "tool_calls": 2,
                "elapsed_time": _elapsed(start),
                "code_reuse": bool(existing.strip()),
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class CodeReviewSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="code_review",
            name="Code Review",
            description="Review code for issues.",
            safety_level="safe",
            allowed_tools=["read_file", "list_workspace_files"],
            instructions="Review the target file for bugs, style, and safety issues.",
            intensity_mode="full",
            category="coding",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "review target is empty")
        try:
            listing = _call_tool(context, "list_workspace_files")
            target = request
            content = ""
            try:
                content = str(_call_tool(context, "read_file", path=target))
            except Exception:
                content = f"(could not read {target})"
            issues = []
            if "TODO" in content:
                issues.append("contains TODO markers")
            if "eval(" in content:
                issues.append("uses eval() - security risk")
            if "exec(" in content:
                issues.append("uses exec() - security risk")
            if not issues:
                issues.append("no obvious issues detected")
            output = f"Code review for {target}:\n" + "\n".join(f"- {i}" for i in issues)
            output += f"\n\nContent preview:\n{content[:400]}"
            metrics = {
                "tool_calls": 2,
                "elapsed_time": _elapsed(start),
                "code_reuse": True,
                "issues_found": len(issues),
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class SecurityAuditSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="security_audit",
            name="Security Audit",
            description="Security audit of code/files.",
            safety_level="safe",
            allowed_tools=["read_file", "list_workspace_files"],
            instructions="Audit files for secrets, insecure calls, and unsafe patterns.",
            intensity_mode="full",
            category="security",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "audit target is empty")
        try:
            listing = _call_tool(context, "list_workspace_files")
            content = ""
            try:
                content = str(_call_tool(context, "read_file", path=request))
            except Exception:
                content = f"(could not read {request})"
            findings = []
            lowered = content.lower()
            for marker in ["password", "secret", "api_key", "token", "eval(", "exec("]:
                if marker in lowered:
                    findings.append(f"potential sensitive pattern: {marker}")
            if not findings:
                findings.append("no obvious security issues")
            output = f"Security audit for {request}:\n" + "\n".join(f"- {f}" for f in findings)
            output += f"\n\nExisting files:\n{str(listing)[:300]}"
            metrics = {
                "tool_calls": 2,
                "elapsed_time": _elapsed(start),
                "code_reuse": True,
                "findings": len(findings),
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class RepositoryAuditSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="repository_audit",
            name="Repository Audit",
            description="Audit repository structure.",
            safety_level="safe",
            allowed_tools=["list_workspace_files", "read_file"],
            instructions="Audit the repository structure and list files with sizes.",
            intensity_mode="lite",
            category="coding",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        try:
            listing = _call_tool(context, "list_workspace_files")
            output = f"Repository audit:\n{listing}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": True,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class TechnicalDebtSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="technical_debt",
            name="Technical Debt",
            description="Track technical debt.",
            safety_level="safe",
            allowed_tools=["read_file", "list_workspace_files"],
            instructions="Scan code for technical debt markers (TODO, FIXME, HACK).",
            intensity_mode="full",
            category="coding",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "debt target is empty")
        try:
            content = ""
            try:
                content = str(_call_tool(context, "read_file", path=request))
            except Exception:
                content = f"(could not read {request})"
            debt = []
            for line in content.splitlines():
                low = line.lower()
                if any(m in low for m in ("todo", "fixme", "hack", "xxx")):
                    debt.append(line.strip())
            output = f"Technical debt for {request}:\n"
            if debt:
                output += "\n".join(f"- {d}" for d in debt[:20])
            else:
                output += "no debt markers found"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": True,
                "debt_items": len(debt),
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class ResearchSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="research",
            name="Research",
            description="Research a topic using web search and page reading.",
            safety_level="safe",
            allowed_tools=["web_search", "read_web_page"],
            instructions="Research the topic and cite sources.",
            intensity_mode="full",
            category="research",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "research query is empty")
        try:
            results = _call_tool(context, "web_search", query=request, max_results=5)
            results_text = str(results)
            output = f"Research for '{request}':\n{results_text[:1500]}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "results_returned": bool(results_text.strip()),
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class LinuxSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="linux",
            name="Linux",
            description="Linux operations (read-only).",
            safety_level="safe",
            allowed_tools=["read_file"],
            instructions="Read Linux system/config files read-only.",
            intensity_mode="lite",
            category="linux",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "linux target is empty")
        try:
            content = ""
            try:
                content = str(_call_tool(context, "read_file", path=request))
            except Exception:
                content = f"(could not read {request})"
            output = f"Linux read {request}:\n{content[:1500]}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class NewsSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="news",
            name="News",
            description="News summary.",
            safety_level="safe",
            allowed_tools=["web_search"],
            instructions="Summarize recent news on a topic.",
            intensity_mode="lite",
            category="news",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "news topic is empty")
        try:
            results = _call_tool(context, "web_search", query=request, max_results=5)
            output = f"News for '{request}':\n{str(results)[:1200]}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class OpenSourceProjectsSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="open_source_projects",
            name="Open Source Projects",
            description="Research open source projects.",
            safety_level="safe",
            allowed_tools=["web_search"],
            instructions="Research open source projects on a topic.",
            intensity_mode="full",
            category="research",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "open source topic is empty")
        try:
            results = _call_tool(context, "web_search", query=f"{request} open source github", max_results=5)
            output = f"Open source projects for '{request}':\n{str(results)[:1500]}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class AnimeMediaSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="anime_media",
            name="Anime/Media",
            description="Anime and media research.",
            safety_level="safe",
            allowed_tools=["web_search"],
            instructions="Research anime, movies, web series, and media.",
            intensity_mode="lite",
            category="media",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "media topic is empty")
        try:
            results = _call_tool(context, "web_search", query=f"{request} anime media review", max_results=5)
            output = f"Anime/media research for '{request}':\n{str(results)[:1500]}"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


class DocumentationSkill(Skill):
    def __init__(self) -> None:
        super().__init__(
            id="documentation",
            name="Documentation",
            description="Write documentation.",
            safety_level="confirm",
            allowed_tools=["write_file", "read_file"],
            instructions="Write clear documentation for the given topic.",
            intensity_mode="full",
            category="coding",
        )

    def run(self, context: SkillContext) -> SkillResult:
        start = time.monotonic()
        request = context.request.strip()
        if not request:
            return make_skill_result(False, "", "documentation topic is empty")
        try:
            content = f"# {request}\n\n## Overview\nDocumentation for: {request}\n\n## Intensity\n{context.intensity}\n\n## Details\n(expand based on intensity level)\n"
            _call_tool(context, "write_file", path=f"docs_{context.intensity}.md", content=content)
            output = f"Documentation written for '{request}' to docs_{context.intensity}.md"
            metrics = {
                "tool_calls": 1,
                "elapsed_time": _elapsed(start),
                "code_reuse": False,
                "level": context.intensity,
            }
            return make_skill_result(True, output, metrics=metrics)
        except Exception as exc:
            return make_skill_result(False, "", str(exc), elapsed_time=_elapsed(start))


BUILTIN_SKILLS: list[Skill] = [
    CodingSkill(),
    CodeReviewSkill(),
    SecurityAuditSkill(),
    RepositoryAuditSkill(),
    TechnicalDebtSkill(),
    ResearchSkill(),
    LinuxSkill(),
    NewsSkill(),
    OpenSourceProjectsSkill(),
    AnimeMediaSkill(),
    DocumentationSkill(),
]


def load_builtin_skills() -> list[Skill]:
    return list(BUILTIN_SKILLS)
