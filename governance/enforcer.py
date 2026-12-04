from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BudgetState:
    tool_calls: int = 0
    total_time_seconds: float = 0.0
    last_tool: str | None = None


class BudgetEnforcer:
    """Tracks per-agent tool usage and enforces budgets.

    The enforcer is stateful and not thread-safe by default; callers that share
    an enforcer across threads must provide their own locking.
    """

    def __init__(
        self,
        tool_budget: int = 0,
        time_budget_seconds: int = 0,
        retry_limit: int = 3,
    ) -> None:
        self.tool_budget = tool_budget
        self.time_budget_seconds = time_budget_seconds
        self.retry_limit = retry_limit
        self.state = BudgetState()

    def can_run_tool(self, tool_name: str) -> tuple[bool, str]:
        """Return (allowed, reason) before a tool runs."""
        if self.tool_budget > 0 and self.state.tool_calls >= self.tool_budget:
            return False, f"tool budget exhausted ({self.tool_budget})"
        return True, ""

    def record_tool_call(
        self,
        tool_name: str,
        elapsed_seconds: float,
    ) -> None:
        self.state.tool_calls += 1
        self.state.total_time_seconds += elapsed_seconds
        self.state.last_tool = tool_name

    def is_over_time_budget(self) -> tuple[bool, str]:
        """Return (over, reason) if the time budget has been exceeded."""
        if self.time_budget_seconds > 0 and self.state.total_time_seconds >= self.time_budget_seconds:
            return True, f"time budget exceeded ({self.time_budget_seconds}s)"
        return False, ""

    def remaining_tool_calls(self) -> int:
        if self.tool_budget <= 0:
            return -1  # unlimited
        return max(0, self.tool_budget - self.state.tool_calls)

    def remaining_time_seconds(self) -> float:
        if self.time_budget_seconds <= 0:
            return -1.0  # unlimited
        return max(0.0, self.time_budget_seconds - self.state.total_time_seconds)

    def can_afford(self, tool_name: str, estimated_seconds: float = 0.0) -> tuple[bool, str]:
        """Combined check: can we run this tool given current budgets?"""""
        ok, reason = self.can_run_tool(tool_name)
        if not ok:
            return False, reason
        over, time_reason = self.is_over_time_budget()
        if over:
            return False, time_reason
        if estimated_seconds > 0:
            projected = self.state.total_time_seconds + estimated_seconds
            if self.time_budget_seconds > 0 and projected >= self.time_budget_seconds:
                return False, f"time budget would be exceeded ({self.time_budget_seconds}s)"
        return True, ""
