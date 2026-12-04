from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentRole:
    id: str
    name: str
    description: str
    system_prompt: str
    allowed_tools: list[str] = field(default_factory=list)
    safety_level: str = "safe"


@dataclass
class AgentGoal:
    id: str
    agent_id: str
    description: str
    status: str = "pending"  # pending/in_progress/completed/failed


@dataclass
class Project:
    id: str
    name: str
    description: str = ""
    owner_agent_id: str | None = None
    created_at: str = ""
    updated_at: str = ""


@dataclass
class OrgTask:
    id: str
    project_id: str | None = None
    name: str = ""
    description: str = ""
    status: str = "planned"  # planned/assigned/running/blocked/waiting_for_approval/completed/failed/cancelled
    assignee_agent_id: str | None = None
    dependencies: list[str] = field(default_factory=list)
    budget_tokens: int = 0
    time_budget_seconds: int = 0
    retry_limit: int = 3
    model_settings: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


@dataclass
class TaskAssignment:
    id: str
    task_id: str
    agent_id: str
    assigned_at: str = ""
    completed_at: str | None = None


@dataclass
class Dependency:
    id: str
    task_id: str
    depends_on_task_id: str


@dataclass
class Approval:
    id: str
    requester_agent_id: str
    action: str
    reason: str = ""
    timestamp: str = ""
    final_result: str | None = None
    status: str = "pending"  # pending/approved/denied


@dataclass
class Budget:
    id: str
    agent_id: str
    tool_budget: int = 0
    time_budget_seconds: int = 0
    retry_limit: int = 3
    model_settings: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActivityEvent:
    id: str
    agent_id: str
    task_id: str | None = None
    event_type: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
