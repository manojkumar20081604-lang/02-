from __future__ import annotations

import unittest

from skills.base import Skill, SkillContext, SkillResult, make_skill_result
from skills.builtin import load_builtin_skills


class SkillTests(unittest.TestCase):
    def test_builtin_skills_load(self) -> None:
        skills = load_builtin_skills()
        self.assertGreater(len(skills), 0)
        ids = {s.id for s in skills}
        expected = {
            "coding",
            "code_review",
            "security_audit",
            "repository_audit",
            "technical_debt",
            "research",
            "linux",
            "news",
            "open_source_projects",
            "anime_media",
            "documentation",
        }
        self.assertEqual(ids, expected)

    def test_skill_definition(self) -> None:
        skills = load_builtin_skills()
        coding = next(s for s in skills if s.id == "coding")
        d = coding.definition()
        self.assertEqual(d["id"], "coding")
        self.assertEqual(d["name"], "Coding")
        self.assertIn("write_file", d["allowed_tools"])
        self.assertEqual(d["safety_level"], "confirm")

    def test_skill_has_redact_arguments(self) -> None:
        skills = load_builtin_skills()
        for s in skills:
            self.assertIsInstance(s.redact_arguments, tuple)

    def test_make_skill_result(self) -> None:
        r = make_skill_result(True, "done", metrics={"a": 1})
        self.assertTrue(r.success)
        self.assertEqual(r.output, "done")
        self.assertIsInstance(r.metrics, dict)

        r2 = make_skill_result(False, "", "err")
        self.assertFalse(r2.success)
        self.assertEqual(r2.error, "err")


class SkillExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skills = load_builtin_skills()
        self.skill_map = {s.id: s for s in self.skills}

    def _make_ctx(
        self,
        request: str = "test request",
        intensity: str = "lite",
        tools: dict | None = None,
    ) -> SkillContext:
        return SkillContext(
            request=request,
            intensity=intensity,
            tools=tools or {},
        )

    def test_coding_skill(self) -> None:
        skill = self.skill_map["coding"]
        ctx = self._make_ctx(
            request="write a hello world function",
            intensity="lite",
            tools={
                "list_workspace_files": lambda: [],
                "write_file": lambda path, content: None,
            },
        )
        result = skill.run(ctx)
        self.assertTrue(result.success)
        self.assertIn("Implemented", result.output)

    def test_code_review_skill(self) -> None:
        skill = self.skill_map["code_review"]
        ctx = self._make_ctx(
            request="review my code",
            intensity="full",
            tools={
                "list_workspace_files": lambda: [],
                "read_file": lambda p: "def foo():\n    pass\n",
            },
        )
        result = skill.run(ctx)
        self.assertTrue(result.success)
        self.assertIn("Code review", result.output)

    def test_security_audit_skill(self) -> None:
        skill = self.skill_map["security_audit"]
        ctx = self._make_ctx(
            request="audit my code",
            intensity="full",
            tools={
                "list_workspace_files": lambda: [],
                "read_file": lambda p: "password = 'secret123'\n",
            },
        )
        result = skill.run(ctx)
        self.assertTrue(result.success)
        self.assertIn("audit", result.output.lower())

    def test_browser_skill_missing_tool(self) -> None:
        skill = self.skill_map["research"]
        ctx = self._make_ctx(
            request="research something",
            intensity="lite",
            tools={},
        )
        result = skill.run(ctx)
        self.assertFalse(result.success)
        self.assertIsNotNone(result.error)


if __name__ == "__main__":
    unittest.main()
