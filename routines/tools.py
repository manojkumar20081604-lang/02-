from brain.memory import Memory
from routines import schedule
from tools.registry import Permission, ResultStatus, Tool, ToolResult

ACTIONS = {"reminder", "instruction", "task"}
SCHEDULES = {"once", "daily", "weekly", "monthly", "interval", "idle", "startup"}


def routine_tools(memory: Memory) -> list[Tool]:
    def add_routine(
        name: str,
        action: str,
        payload: str,
        schedule_name: str,
        when: str = "",
    ) -> ToolResult:
        name = name.strip()
        action = action.strip().lower()
        payload = payload.strip()
        schedule_name = schedule_name.strip().lower()
        when = when.strip()

        if not name:
            raise ValueError("name cannot be empty")
        if action not in ACTIONS:
            raise ValueError("action must be reminder, instruction, or task")
        if not payload:
            raise ValueError("payload cannot be empty")
        if schedule_name not in SCHEDULES:
            raise ValueError(
                "schedule must be once, daily, weekly, monthly, interval, idle, "
                "or startup"
            )
        if schedule_name != "startup" and not when:
            raise ValueError("when is required for this schedule")

        next_run = schedule.first_run(schedule_name, when)
        if schedule_name == "once" and next_run <= schedule.now_local():
            raise ValueError("once time is in the past")

        routine_id = memory.create_routine(
            name,
            action,
            payload,
            schedule_name,
            when,
            schedule.to_utc(next_run),
        )
        label = schedule.describe(schedule_name, when)
        return ToolResult(
            ResultStatus.DONE,
            f"Scheduled routine #{routine_id} '{name}' ({action}) {label}; "
            f"next run {schedule.display_utc(schedule.to_utc(next_run))}.",
        )

    def list_routines(include_disabled: bool = True) -> str:
        routines = memory.list_routines(include_disabled=include_disabled)
        if not routines:
            return "No routines scheduled."
        lines = []
        for routine in routines:
            status = "enabled" if int(routine["enabled"]) else "disabled"
            lines.append(
                f"#{routine['id']} [{status}] {routine['name']}: {routine['action']} "
                f"{schedule.describe(routine['schedule'], routine['when_value'])}; "
                f"next {schedule.display_utc(routine.get('next_run'))}; "
                f"payload: {routine['payload']}"
            )
        return "\n".join(lines)

    def remove_routine(routine_id: int) -> ToolResult:
        try:
            routine_id = int(routine_id)
        except (TypeError, ValueError):
            raise ValueError("routine_id must be an integer")
        if not memory.delete_routine(routine_id):
            return ToolResult(ResultStatus.FAILED, f"No routine #{routine_id}.")
        return ToolResult(ResultStatus.DONE, f"Removed routine #{routine_id}.")

    return [
        Tool(
            name="add_routine",
            description=(
                "Schedule a recurring reminder, instruction, or background task. "
                "Use daily/weekly/monthly/interval/idle/once/startup schedules."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Short routine name.",
                    },
                    "action": {
                        "type": "string",
                        "enum": ["reminder", "instruction", "task"],
                        "description": "What to do when the routine fires.",
                    },
                    "payload": {
                        "type": "string",
                        "description": "Reminder text, instruction, or task request.",
                    },
                    "schedule_name": {
                        "type": "string",
                        "enum": [
                            "once",
                            "daily",
                            "weekly",
                            "monthly",
                            "interval",
                            "idle",
                            "startup",
                        ],
                        "description": "Schedule type.",
                    },
                    "when": {
                        "type": "string",
                        "description": (
                            "once: ISO time; daily: HH:MM; weekly: 'Friday 17:00'; "
                            "monthly: '1 09:00'; interval: minutes; idle: minutes "
                            "of inactivity; startup: empty."
                        ),
                    },
                },
                "required": ["name", "action", "payload", "schedule_name"],
            },
            permission=Permission.SAFE,
            func=add_routine,
        ),
        Tool(
            name="list_routines",
            description="List scheduled routines, their next run, and whether they are enabled.",
            parameters={
                "type": "object",
                "properties": {
                    "include_disabled": {
                        "type": "boolean",
                        "description": "Include disabled and completed routines.",
                    }
                },
            },
            permission=Permission.SAFE,
            func=list_routines,
        ),
        Tool(
            name="remove_routine",
            description="Delete a scheduled routine by its numeric id.",
            parameters={
                "type": "object",
                "properties": {
                    "routine_id": {
                        "type": "integer",
                        "description": "Routine id from list_routines.",
                    }
                },
                "required": ["routine_id"],
            },
            permission=Permission.CONFIRM,
            func=remove_routine,
        ),
    ]
