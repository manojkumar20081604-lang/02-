from __future__ import annotations

import unittest

from governance.enforcer import BudgetEnforcer
from governance.policy import PolicyEngine


class PolicyEngineTests(unittest.TestCase):
    def test_allow_all_when_empty(self) -> None:
        p = PolicyEngine()
        self.assertTrue(p.can_use_tool("any_tool"))
        self.assertTrue(p.can_access_website("https://anything.com"))
        self.assertTrue(p.can_access_repository("/any/path"))
        self.assertTrue(p.can_run_command("any_cmd"))

    def test_allowed_tools(self) -> None:
        p = PolicyEngine(allowed_tools=["read_file", "web_search"])
        self.assertTrue(p.can_use_tool("read_file"))
        self.assertTrue(p.can_use_tool("web_search"))
        self.assertFalse(p.can_use_tool("delete_file"))

    def test_allowed_websites(self) -> None:
        p = PolicyEngine(allowed_websites=["example.com", "docs.python.org"])
        self.assertTrue(p.can_access_website("https://example.com/page"))
        self.assertTrue(p.can_access_website("https://docs.python.org/3/"))
        self.assertTrue(p.can_access_website("https://sub.example.com/x"))
        self.assertFalse(p.can_access_website("https://evil.com/"))

    def test_allowed_repositories(self) -> None:
        p = PolicyEngine(allowed_repositories=["/workspace/project"])
        self.assertTrue(p.can_access_repository("/workspace/project/file.txt"))
        self.assertFalse(p.can_access_repository("/etc/passwd"))

    def test_can_execute_combined(self) -> None:
        p = PolicyEngine(allowed_tools=["web_search"], allowed_websites=["example.com"])
        ok, reason = p.can_execute("web_search", "https://example.com")
        self.assertTrue(ok)
        self.assertEqual(reason, "")

        ok, reason = p.can_execute("delete_file")
        self.assertFalse(ok)
        self.assertIn("not allowed", reason)

        ok, reason = p.can_execute("web_search", "https://evil.com")
        self.assertFalse(ok)
        self.assertIn("not allowed", reason)


class BudgetEnforcerTests(unittest.TestCase):
    def test_unlimited_by_default(self) -> None:
        e = BudgetEnforcer()
        ok, reason = e.can_run_tool("any_tool")
        self.assertTrue(ok)
        self.assertEqual(reason, "")

    def test_tool_budget(self) -> None:
        e = BudgetEnforcer(tool_budget=2)
        ok, reason = e.can_run_tool("tool1")
        self.assertTrue(ok)
        e.record_tool_call("tool1", 0.1)
        ok, reason = e.can_run_tool("tool1")
        self.assertTrue(ok)
        e.record_tool_call("tool1", 0.1)
        ok, reason = e.can_run_tool("tool1")
        self.assertFalse(ok)
        self.assertIn("budget exhausted", reason)

    def test_time_budget(self) -> None:
        e = BudgetEnforcer(time_budget_seconds=1.0)
        e.record_tool_call("tool1", 0.6)
        ok, reason = e.can_afford("tool2", estimated_seconds=0.5)
        self.assertFalse(ok)
        self.assertIn("time budget", reason)

    def test_remaining(self) -> None:
        e = BudgetEnforcer(tool_budget=5, time_budget_seconds=100.0)
        e.record_tool_call("t1", 10.0)
        e.record_tool_call("t2", 20.0)
        self.assertEqual(e.remaining_tool_calls(), 3)
        self.assertAlmostEqual(e.remaining_time_seconds(), 70.0, places=1)

    def test_unlimited_returns_negative(self) -> None:
        e = BudgetEnforcer()
        self.assertEqual(e.remaining_tool_calls(), -1)
        self.assertEqual(e.remaining_time_seconds(), -1.0)

    def test_can_afford(self) -> None:
        e = BudgetEnforcer(tool_budget=2, time_budget_seconds=10.0)
        ok, reason = e.can_afford("tool1", estimated_seconds=5.0)
        self.assertTrue(ok)
        e.record_tool_call("tool1", 6.0)
        ok, reason = e.can_afford("tool2", estimated_seconds=5.0)
        self.assertFalse(ok)
        self.assertIn("time budget", reason)


if __name__ == "__main__":
    unittest.main()
