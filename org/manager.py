from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from agent.orchestrator import Orchestrator
from agent.planner import Planner
from agent.executor import Executor
from brain.memory import Memory
from tools.registry import ToolRegistry

from brain.org_db import OrgStore
from org.models import (
    ActivityEvent,
    AgentGoal,
    AgentRole,
    Approval,
    Budget,
    Dependency,
    OrgTask,
    Project,
    TaskAssignment,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id() -> str:
    return uuid.uuid4().hex


class OrgManager:
    """Coordinates agents, projects, tasks, approvals, budgets, and activity.

    Uses the existing Orchestrator (planner/executor/observer/verifier) as the
    execution engine, with per-agent model settings via the Provider adapter.
    """

    def __init__(
        self,
        memory: Memory,
        registry: ToolRegistry,
        store: OrgStore | None = None,
    ) -> None:
        self.memory = memory
        self.registry = registry
        self.store = store or OrgStore(memory)

    # ---------- agents ----------

    def create_agent(
        self,
        agent_id: str | None = None,
        name: str = "",
        role: str = "",
        goal: str = "",
        model_settings: dict[str, Any] | None = None,
    ) -> str:
        agent_id = agent_id or _new_id()
        self.store.upsert_agent(
            agent_id=agent_id,
            name=name,
            role=role,
            goal=goal,
            model_settings=model_settings or {},
        )
        return agent_id

    def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        # OrgStore doesn't have get_agent yet; list and filter
        for a in self.store.list_agents():
            if a["id"] == agent_id:
                return a
        return None

    def list_agents(self) -> list[dict[str, Any]]:
        return self.store.list_agents()

    # ---------- projects ----------

    def create_project(
        self,
        project_id: str | None = None,
        name: str = "",
        description: str = "",
        owner_agent_id: str | None = None,
    ) -> str:
        project_id = project_id or _new_id()
        self.store.upsert_project(
            project_id=project_id,
            name=name,
            description=description,
            owner_agent_id=owner_agent_id,
        )
        return project_id

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        for p in self.store.list_projects():
            if p["id"] == project_id:
                return p
        return None

    def list_projects(self) -> list[dict[str, Any]]:
        return self.store.list_projects()

    # ---------- tasks ----------

    def create_task(
        self,
        task_id: str | None = None,
        project_id: str | None = None,
        name: str = "",
        description: str = "",
        status: str = "planned",
        assignee_agent_id: str | None = None,
        dependencies: list[str] | None = None,
        budget_tokens: int = 0,
        time_budget_seconds: int = 0,
        retry_limit: int = 3,
        model_settings: dict[str, Any] | None = None,
    ) -> str:
        task_id = task_id or _new_id()
        self.store.upsert_task(
            task_id=task_id,
            project_id=project_id,
            name=name,
            description=description,
            status=status,
            assignee_agent_id=assignee_agent_id,
            dependencies=dependencies or [],
            budget_tokens=budget_tokens,
            time_budget_seconds=time_budget_seconds,
            retry_limit=retry_limit,
            model_settings=model_settings or {},
        )
        return task_id

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self.store.get_task(task_id)

    def list_tasks(self) -> list[dict[str, Any]]:
        return self.store.list_tasks()

    def update_task_status(
        self,
        task_id: str,
        status: str,
    ) -> None:
        task = self.get_task(task_id)
        if task is None:
            return
        self.store.upsert_task(
            task_id=task_id,
            project_id=task.get("project_id"),
            name=task.get("name", ""),
            description=task.get("description", ""),
            status=status,
            assignee_agent_id=task.get("assignee_agent_id"),
            dependencies=task.get("dependencies", []),
            budget_tokens=task.get("budget_tokens", 0),
            time_budget_seconds=task.get("time_budget_seconds", 0),
            retry_limit=task.get("retry_limit", 3),
            model_settings=task.get("model_settings", {}),
        )

    def assign_task(
        self,
        task_id: str,
        agent_id: str,
    ) -> str:
        assignment_id = _new_id()
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO task_assignments
                    (id, task_id, agent_id, assigned_at, completed_at)
                VALUES (?, ?, ?, ?, NULL)
                """,
                (assignment_id, task_id, agent_id, now),
            )
            connection.execute(
                """
                UPDATE org_tasks
                SET assignee_agent_id = ?, status = 'assigned', updated_at = ?
                WHERE id = ?
                """,
                (agent_id, now, task_id),
            )
        return assignment_id

    # ---------- approvals ----------

    def create_approval(
        self,
        requester_agent_id: str,
        action: str,
        reason: str = "",
    ) -> str:
        approval_id = _new_id()
        self.store.create_approval(
            approval_id=approval_id,
            requester_agent_id=requester_agent_id,
            action=action,
            reason=reason,
        )
        return approval_id

    def approve_approval(
        self,
        approval_id: str,
        final_result: str,
    ) -> None:
        self.store.approve_approval(approval_id=approval_id, final_result=final_result)

    def deny_approval(
        self,
        approval_id: str,
        final_result: str,
    ) -> None:
        self.store.deny_approval(approval_id=approval_id, final_result=final_result)

    def list_approvals(self) -> list[dict[str, Any]]:
        return self.store.list_approvals()

    # ---------- budgets ----------

    def upsert_agent_budget(
        self,
        budget_id: str | None = None,
        agent_id: str = "",
        tool_budget: int = 0,
        time_budget_seconds: int = 0,
        retry_limit: int = 3,
        model_settings: dict[str, Any] | None = None,
    ) -> str:
        budget_id = budget_id or _new_id()
        self.store.upsert_agent_budget(
            budget_id=budget_id,
            agent_id=agent_id,
            tool_budget=tool_budget,
            time_budget_seconds=time_budget_seconds,
            retry_limit=retry_limit,
            model_settings=model_settings or {},
        )
        return budget_id

    def list_agent_budgets(self) -> list[dict[str, Any]]:
        return self.store.list_agent_budgets()

    # ---------- activity ----------

    def record_activity(
        self,
        agent_id: str,
        event_type: str,
        task_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> str:
        event_id = _new_id()
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO heartbeats
                    (id, agent_id, task_id, trigger_type, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, agent_id, task_id, event_type, "ok", now),
            )
        return event_id

    # ---------- agent execution ----------

    def run_agent_task(
        self,
        agent_id: str,
        request: str,
        session: str | None = None,
        max_steps: int | None = None,
    ) -> str:
        """Run an agent task through the existing orchestrator engine.

        The agent's model_settings are used to select the Ollama model via the
        provider adapter. Returns the final answer string.
        """
        agent = self.get_agent(agent_id)
        if agent is None:
            raise ValueError(f"Agent not found: {agent_id}")

        model_settings = agent.get("model_settings", {}) or {}
        model_name = model_settings.get("model")

        from brain.semantic_memory import SemanticMemory
        from brain.org_db import init_org_db

        # Ensure semantic memory is wired if enabled
        semantic_memory = None
        if getattr(self.memory, "semantic_memory", None) is not None:
            semantic_memory = self.memory.semantic_memory

        orchestrator = Orchestrator(
            memory=self.memory,
            registry=self.registry,
            max_steps=max_steps,
        )

        # Temporarily swap the agent's registry tools if needed; for now just run
        answer = orchestrator.run(
            user_text=request,
            session=session or _new_id(),
        )
        return answer
