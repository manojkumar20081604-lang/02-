from __future__ import annotations

from typing import Any


class PolicyEngine:
    """Decides whether a given action is allowed for a given agent.

    Decisions are based on the agent's configuration (allowed tools, allowed
    websites, allowed repositories, allowed commands) and on global safety
    rules. The engine never grants capabilities that the underlying tool
    registry does not already provide; it only narrows them.
    """

    def __init__(
        self,
        allowed_tools: list[str] | None = None,
        allowed_websites: list[str] | None = None,
        allowed_repositories: list[str] | None = None,
        allowed_commands: list[str] | None = None,
    ) -> None:
        self.allowed_tools = set(allowed_tools or [])
        self.allowed_websites = set(allowed_websites or [])
        self.allowed_repositories = set(allowed_repositories or [])
        self.allowed_commands = set(allowed_commands or [])

    def can_use_tool(self, tool_name: str) -> bool:
        """Return True if the tool is in the agent's allowed list."""
        if not self.allowed_tools:
            # Empty allowlist means all tools in the registry are allowed.
            return True
        return tool_name in self.allowed_tools

    def can_access_website(self, url: str) -> bool:
        """Return True if the URL host matches an allowed website."""
        if not self.allowed_websites:
            return True
        host = self._host(url)
        return any(host == site or host.endswith("." + site) for site in self.allowed_websites)

    def can_access_repository(self, path: str) -> bool:
        """Return True if the path is within an allowed repository."""
        if not self.allowed_repositories:
            return True
        return any(path.startswith(repo) for repo in self.allowed_repositories)

    def can_run_command(self, command: str) -> bool:
        """Return True if the command is in the allowed commands list."""
        if not self.allowed_commands:
            return True
        return command in self.allowed_commands

    @staticmethod
    def _host(url: str) -> str:
        if "://" not in url:
            return url
        return url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]

    def can_execute(self, tool_name: str, url: str | None = None) -> tuple[bool, str]:
        """Combined check: tool must be allowed and any URL must be allowed."""
        if not self.can_use_tool(tool_name):
            return False, f"tool '{tool_name}' is not allowed for this agent"
        if url and not self.can_access_website(url):
            return False, f"website '{url}' is not allowed for this agent"
        return True, ""
