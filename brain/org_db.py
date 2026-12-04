from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


ORG_SCHEMA: list[tuple[str, str]] = [
    (
        "001_create_skills",
        """
        CREATE TABLE IF NOT EXISTS skills (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            safety_level TEXT NOT NULL DEFAULT 'safe',
            allowed_tools TEXT NOT NULL DEFAULT '[]',
            instructions TEXT NOT NULL DEFAULT '',
            intensity_mode TEXT NOT NULL DEFAULT 'lite',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        "002_create_agents",
        """
        CREATE TABLE IF NOT EXISTS agents (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            goal TEXT NOT NULL DEFAULT '',
            model_settings TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        "003_create_projects",
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            owner_agent_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        "004_create_org_tasks",
        """
        CREATE TABLE IF NOT EXISTS org_tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned',
            assignee_agent_id TEXT,
            dependencies TEXT NOT NULL DEFAULT '[]',
            budget_tokens INTEGER NOT NULL DEFAULT 0,
            time_budget_seconds INTEGER NOT NULL DEFAULT 0,
            retry_limit INTEGER NOT NULL DEFAULT 3,
            model_settings TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        "005_create_task_assignments",
        """
        CREATE TABLE IF NOT EXISTS task_assignments (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            assigned_at TEXT NOT NULL,
            completed_at TEXT
        );
        """,
    ),
    (
        "006_create_approvals",
        """
        CREATE TABLE IF NOT EXISTS approvals (
            id TEXT PRIMARY KEY,
            requester_agent_id TEXT NOT NULL,
            action TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            timestamp TEXT NOT NULL,
            final_result TEXT,
            status TEXT NOT NULL DEFAULT 'pending'
        );
        """,
    ),
    (
        "007_create_agent_budgets",
        """
        CREATE TABLE IF NOT EXISTS agent_budgets (
            id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            tool_budget INTEGER NOT NULL DEFAULT 0,
            time_budget_seconds INTEGER NOT NULL DEFAULT 0,
            retry_limit INTEGER NOT NULL DEFAULT 3,
            model_settings TEXT NOT NULL DEFAULT '{}'
        );
        """,
    ),
    (
        "008_create_heartbeats",
        """
        CREATE TABLE IF NOT EXISTS heartbeats (
            id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            task_id TEXT,
            trigger_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ok',
            created_at TEXT NOT NULL
        );
        """,
    ),
    (
        "009_create_schema_migrations",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """,
    ),
]

RESEARCH_SCHEMA: list[tuple[str, str]] = [
    (
        "r001_create_research_sources",
        """
        CREATE TABLE IF NOT EXISTS research_sources (
            id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            publication_date TEXT,
            retrieval_time TEXT NOT NULL,
            quote TEXT NOT NULL DEFAULT '',
            confidence REAL NOT NULL DEFAULT 0.0,
            verification_status TEXT NOT NULL DEFAULT 'unverified',
            created_at TEXT NOT NULL
        );
        """,
    ),
    (
        "r002_create_research_reports",
        """
        CREATE TABLE IF NOT EXISTS research_reports (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            citations TEXT NOT NULL DEFAULT '[]',
            verification_pass INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """,
    ),
]


def _apply_migration(connection: sqlite3.Connection, version: str, sql: str) -> None:
    row = connection.execute(
        "SELECT 1 FROM schema_migrations WHERE version = ?", (version,)
    ).fetchone()
    if row is not None:
        return
    connection.execute(sql)
    connection.execute(
        "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
        (version, _now()),
    )


def run_migrations(connection: sqlite3.Connection) -> list[str]:
    """Run all idempotent schema migrations. Returns list of applied versions."""
    applied: list[str] = []
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    for version, sql in ORG_SCHEMA + RESEARCH_SCHEMA:
        _apply_migration(connection, version, sql)
        applied.append(version)
    return applied


def init_org_db(memory) -> list[str]:
    """Run org + research schema migrations on the memory database connection."""
    with memory._open() as connection:
        return run_migrations(connection)


class OrgStore:
    """CRUD store for org/domain tables backed by the memory database connection."""

    def __init__(self, memory) -> None:
        self.memory = memory

    # ---------- skills ----------

    def upsert_skill(
        self,
        skill_id: str,
        name: str,
        description: str,
        safety_level: str,
        allowed_tools: list[str],
        instructions: str,
        intensity_mode: str,
        category: str,
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO skills
                    (id, name, description, safety_level, allowed_tools,
                     instructions, intensity_mode, category, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description,
                    safety_level=excluded.safety_level,
                    allowed_tools=excluded.allowed_tools,
                    instructions=excluded.instructions,
                    intensity_mode=excluded.intensity_mode,
                    category=excluded.category,
                    updated_at=excluded.updated_at
                """,
                (
                    skill_id,
                    name,
                    description,
                    safety_level,
                    json.dumps(allowed_tools, ensure_ascii=False),
                    instructions,
                    intensity_mode,
                    category,
                    now,
                    now,
                ),
            )

    def list_skills(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM skills ORDER BY name"
            ).fetchall()
        out = []
        for row in rows:
            row = dict(row)
            row["allowed_tools"] = json.loads(row["allowed_tools"] or "[]")
            out.append(row)
        return out

    # ---------- agents ----------

    def upsert_agent(
        self,
        agent_id: str,
        name: str,
        role: str,
        goal: str,
        model_settings: dict[str, Any],
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO agents
                    (id, name, role, goal, model_settings, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    role=excluded.role,
                    goal=excluded.goal,
                    model_settings=excluded.model_settings,
                    updated_at=excluded.updated_at
                """,
                (
                    agent_id,
                    name,
                    role,
                    goal,
                    json.dumps(model_settings, ensure_ascii=False),
                    now,
                    now,
                ),
            )

    def list_agents(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM agents ORDER BY name"
            ).fetchall()
        out = []
        for row in rows:
            row = dict(row)
            row["model_settings"] = json.loads(row["model_settings"] or "{}")
            out.append(row)
        return out

    # ---------- projects ----------

    def upsert_project(
        self,
        project_id: str,
        name: str,
        description: str,
        owner_agent_id: str | None,
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO projects
                    (id, name, description, owner_agent_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description,
                    owner_agent_id=excluded.owner_agent_id,
                    updated_at=excluded.updated_at
                """,
                (project_id, name, description, owner_agent_id, now, now),
            )

    def list_projects(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM projects ORDER BY name"
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- org tasks ----------

    def upsert_task(
        self,
        task_id: str,
        project_id: str | None,
        name: str,
        description: str,
        status: str,
        assignee_agent_id: str | None,
        dependencies: list[str],
        budget_tokens: int,
        time_budget_seconds: int,
        retry_limit: int,
        model_settings: dict[str, Any],
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO org_tasks
                    (id, project_id, name, description, status, assignee_agent_id,
                     dependencies, budget_tokens, time_budget_seconds, retry_limit,
                     model_settings, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    project_id=excluded.project_id,
                    name=excluded.name,
                    description=excluded.description,
                    status=excluded.status,
                    assignee_agent_id=excluded.assignee_agent_id,
                    dependencies=excluded.dependencies,
                    budget_tokens=excluded.budget_tokens,
                    time_budget_seconds=excluded.time_budget_seconds,
                    retry_limit=excluded.retry_limit,
                    model_settings=excluded.model_settings,
                    updated_at=excluded.updated_at
                """,
                (
                    task_id,
                    project_id,
                    name,
                    description,
                    status,
                    assignee_agent_id,
                    json.dumps(dependencies, ensure_ascii=False),
                    budget_tokens,
                    time_budget_seconds,
                    retry_limit,
                    json.dumps(model_settings, ensure_ascii=False),
                    now,
                    now,
                ),
            )

    def list_tasks(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM org_tasks ORDER BY created_at DESC"
            ).fetchall()
        out = []
        for row in rows:
            row = dict(row)
            row["dependencies"] = json.loads(row["dependencies"] or "[]")
            row["model_settings"] = json.loads(row["model_settings"] or "{}")
            out.append(row)
        return out

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self.memory._open() as connection:
            row = connection.execute(
                "SELECT * FROM org_tasks WHERE id = ?", (task_id,)
            ).fetchone()
        if row is None:
            return None
        row = dict(row)
        row["dependencies"] = json.loads(row["dependencies"] or "[]")
        row["model_settings"] = json.loads(row["model_settings"] or "{}")
        return row

    # ---------- approvals ----------

    def create_approval(
        self,
        approval_id: str,
        requester_agent_id: str,
        action: str,
        reason: str,
    ) -> str:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO approvals
                    (id, requester_agent_id, action, reason, timestamp,
                     final_result, status)
                VALUES (?, ?, ?, ?, ?, NULL, 'pending')
                """,
                (approval_id, requester_agent_id, action, reason, now),
            )
        return now

    def approve_approval(
        self,
        approval_id: str,
        final_result: str,
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                UPDATE approvals
                SET final_result = ?, status = 'approved', timestamp = ?
                WHERE id = ?
                """,
                (final_result, now, approval_id),
            )

    def deny_approval(
        self,
        approval_id: str,
        final_result: str,
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                UPDATE approvals
                SET final_result = ?, status = 'denied', timestamp = ?
                WHERE id = ?
                """,
                (final_result, now, approval_id),
            )

    def list_approvals(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM approvals ORDER BY timestamp DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- agent budgets ----------

    def upsert_agent_budget(
        self,
        budget_id: str,
        agent_id: str,
        tool_budget: int,
        time_budget_seconds: int,
        retry_limit: int,
        model_settings: dict[str, Any],
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO agent_budgets
                    (id, agent_id, tool_budget, time_budget_seconds,
                     retry_limit, model_settings)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    tool_budget=excluded.tool_budget,
                    time_budget_seconds=excluded.time_budget_seconds,
                    retry_limit=excluded.retry_limit,
                    model_settings=excluded.model_settings
                """,
                (
                    budget_id,
                    agent_id,
                    tool_budget,
                    time_budget_seconds,
                    retry_limit,
                    json.dumps(model_settings, ensure_ascii=False),
                ),
            )

    def list_agent_budgets(self) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_budgets ORDER BY agent_id"
            ).fetchall()
        out = []
        for row in rows:
            row = dict(row)
            row["model_settings"] = json.loads(row["model_settings"] or "{}")
            out.append(row)
        return out

    # ---------- heartbeats ----------

    def record_heartbeat(
        self,
        heartbeat_id: str,
        agent_id: str,
        task_id: str | None,
        trigger_type: str,
        status: str = "ok",
    ) -> None:
        now = _now()
        with self.memory._open() as connection:
            connection.execute(
                """
                INSERT INTO heartbeats
                    (id, agent_id, task_id, trigger_type, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (heartbeat_id, agent_id, task_id, trigger_type, status, now),
            )

    def list_heartbeats(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.memory._open() as connection:
            rows = connection.execute(
                "SELECT * FROM heartbeats ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]

