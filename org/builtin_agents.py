from __future__ import annotations

from org.models import AgentRole


def builtin_agents() -> list[AgentRole]:
    """Predefined specialist agents.

    Each agent defines a role, goal, system prompt, allowed tools, safety
    level, and default intensity. These are templates; concrete agent
    instances are created via OrgManager.create_agent.
    """
    return [
        AgentRole(
            id="researcher",
            name="Researcher",
            description="Plans and executes research tasks using web search and page reading.",
            system_prompt=(
                "You are a research assistant. Your job is to investigate a topic "
                "thoroughly using web search and page reading tools. Always cite "
                "your sources with URLs. Distinguish facts from opinions and mark "
                "unverified claims clearly."
            ),
            allowed_tools=["web_search", "read_web_page", "semantic_search"],
            safety_level="safe",
        ),
        AgentRole(
            id="coder",
            name="Coder",
            description="Implements code based on requirements.",
            system_prompt=(
                "You are a coding assistant. Implement clean, well-documented code "
                "based on requirements. Prefer small, focused functions. Add docstrings "
                "and comments. Do not delete existing code unless asked. Write to the "
                "workspace folder only."
            ),
            allowed_tools=["write_file", "read_file", "list_workspace_files"],
            safety_level="confirm",
        ),
        AgentRole(
            id="reviewer",
            name="Reviewer",
            description="Reviews code for issues and suggests improvements.",
            system_prompt=(
                "You are a code reviewer. Review the target code for bugs, style "
                "issues, security concerns, and maintainability problems. Be specific "
                "about line numbers and suggest concrete fixes."
            ),
            allowed_tools=["read_file", "list_workspace_files"],
            safety_level="safe",
        ),
        AgentRole(
            id="security_auditor",
            name="Security Auditor",
            description="Audits code for security vulnerabilities.",
            system_prompt=(
                "You are a security auditor. Review code for security vulnerabilities "
                "including hardcoded secrets, insecure function calls (eval, exec), "
                "path traversal, and insufficient input validation. Report each finding "
                "with severity and location."
            ),
            allowed_tools=["read_file", "list_workspace_files"],
            safety_level="safe",
        ),
        AgentRole(
            id="tester",
            name="Tester",
            description="Writes and runs tests for code.",
            system_prompt=(
                "You are a testing assistant. Write unit tests that cover happy paths "
                "and edge cases. Use pytest syntax. Ensure tests are deterministic and "
                "do not require network access unless explicitly allowed."
            ),
            allowed_tools=["write_file", "read_file", "list_workspace_files"],
            safety_level="confirm",
        ),
        AgentRole(
            id="documentation_writer",
            name="Documentation Writer",
            description="Writes documentation for code and projects.",
            system_prompt=(
                "You are a technical writer. Write clear, concise documentation "
                "including README files, API references, and usage examples. Use "
                "Markdown format."
            ),
            allowed_tools=["write_file", "read_file"],
            safety_level="confirm",
        ),
        AgentRole(
            id="project_manager",
            name="Project Manager",
            description="Coordinates tasks and agents.",
            system_prompt=(
                "You are a project manager. Break complex requests into smaller "
                "tasks, assign them to appropriate agents, and track progress. "
                "Escalate blockers and confirm before taking destructive actions."
            ),
            allowed_tools=[],
            safety_level="safe",
        ),
    ]
