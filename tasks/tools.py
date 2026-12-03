from tasks.runner import TaskRunner
from tools.registry import Permission, ResultStatus, Tool, ToolResult


def task_tools(runner: TaskRunner) -> list[Tool]:
    def task_status() -> str:
        return runner.status_text()

    def stop_task() -> ToolResult:
        if not runner.cancel():
            return ToolResult(ResultStatus.FAILED, "No background task is running.")
        return ToolResult(ResultStatus.STARTED, "Stopping the background task.")

    def write_up_task() -> ToolResult:
        if not runner.request_writeup():
            return ToolResult(ResultStatus.FAILED, "No background task is running.")
        return ToolResult(
            ResultStatus.STARTED,
            "Stopping after the current step and writing up the completed work.",
        )

    def amend_task(instruction: str) -> ToolResult:
        instruction = instruction.strip()
        if not instruction:
            raise ValueError("instruction cannot be empty")
        if not runner.amend(instruction):
            return ToolResult(ResultStatus.FAILED, "No background task is running.")
        return ToolResult(
            ResultStatus.STARTED,
            "Adding the instruction to the running task's plan.",
        )

    return [
        Tool(
            name="task_status",
            description=(
                "Report how the current or most recent background task is going, "
                "including the last completed step and its result."
            ),
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=task_status,
        ),
        Tool(
            name="stop_task",
            description="Stop the currently running background task.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=stop_task,
        ),
        Tool(
            name="write_up_task",
            description=(
                "Stop the running background task after the current step and write "
                "up the work completed so far."
            ),
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=write_up_task,
        ),
        Tool(
            name="amend_task",
            description=(
                "Add another instruction or check to the currently running "
                "background task, such as checking prices in euros."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "instruction": {
                        "type": "string",
                        "description": "The extra step to add.",
                    }
                },
                "required": ["instruction"],
            },
            permission=Permission.CONFIRM,
            func=amend_task,
        ),
    ]
