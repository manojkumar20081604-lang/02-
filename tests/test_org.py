from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from brain.memory import Memory
from org.manager import OrgManager
from tools.registry import ToolRegistry


class OrgManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="org-test-")
        self.path = Path(self.temp_dir) / "org-test.db"
        self.memory = Memory(self.path)
        self.memory.init()
        self.registry = ToolRegistry()
        self.org = OrgManager(self.memory, self.registry)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_create_and_get_agent(self) -> None:
        agent_id = self.org.create_agent(
            name="Researcher",
            role="researcher",
            goal="Research topics",
            model_settings={"model": "qwen3:8b"},
        )
        self.assertIsInstance(agent_id, str)
        agent = self.org.get_agent(agent_id)
        self.assertIsNotNone(agent)
        self.assertEqual(agent["name"], "Researcher")
        self.assertEqual(agent["role"], "researcher")

    def test_list_agents(self) -> None:
        self.org.create_agent(name="Agent1", role="researcher", goal="g1")
        self.org.create_agent(name="Agent2", role="coder", goal="g2")
        agents = self.org.list_agents()
        self.assertEqual(len(agents), 2)

    def test_create_and_get_project(self) -> None:
        proj_id = self.org.create_project(
            name="Project Alpha", description="A test project"
        )
        self.assertIsInstance(proj_id, str)
        proj = self.org.get_project(proj_id)
        self.assertIsNotNone(proj)
        self.assertEqual(proj["name"], "Project Alpha")

    def test_create_and_get_task(self) -> None:
        task_id = self.org.create_task(
            name="Task 1",
            description="Do something",
            status="planned",
        )
        self.assertIsInstance(task_id, str)
        task = self.org.get_task(task_id)
        self.assertIsNotNone(task)
        self.assertEqual(task["name"], "Task 1")
        self.assertEqual(task["status"], "planned")

    def test_update_task_status(self) -> None:
        task_id = self.org.create_task(name="Task 1", status="planned")
        self.org.update_task_status(task_id, "completed")
        task = self.org.get_task(task_id)
        self.assertEqual(task["status"], "completed")

    def test_assign_task(self) -> None:
        agent_id = self.org.create_agent(name="Worker", role="coder", goal="g")
        task_id = self.org.create_task(name="Task 1", status="planned")
        assignment_id = self.org.assign_task(task_id, agent_id)
        self.assertIsInstance(assignment_id, str)
        task = self.org.get_task(task_id)
        self.assertEqual(task["assignee_agent_id"], agent_id)
        self.assertEqual(task["status"], "assigned")

    def test_approval_flow(self) -> None:
        approval_id = self.org.create_approval(
            requester_agent_id="agent1",
            action="write_file",
            reason="Need to write config",
        )
        self.assertIsInstance(approval_id, str)
        approvals = self.org.list_approvals()
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["status"], "pending")

        self.org.approve_approval(approval_id, "done")
        approvals = self.org.list_approvals()
        self.assertEqual(approvals[0]["status"], "approved")
        self.assertEqual(approvals[0]["final_result"], "done")

    def test_agent_budget(self) -> None:
        budget_id = self.org.upsert_agent_budget(
            agent_id="agent1",
            tool_budget=100,
            time_budget_seconds=3600,
            retry_limit=3,
        )
        self.assertIsInstance(budget_id, str)
        budgets = self.org.list_agent_budgets()
        self.assertEqual(len(budgets), 1)
        self.assertEqual(budgets[0]["tool_budget"], 100)


if __name__ == "__main__":
    unittest.main()
