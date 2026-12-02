from brain.memory import Memory
from tools.registry import Permission, ResultStatus, Tool, ToolResult


def note_tools(memory: Memory) -> list[Tool]:
    def save_note(content: str) -> ToolResult:
        content = content.strip()
        if not content:
            raise ValueError("content cannot be empty")
        note_id = memory.save_note(content)
        return ToolResult(ResultStatus.DONE, f"Saved note #{note_id}.")

    def list_notes(limit: int = 10) -> str:
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 10

        notes = memory.list_notes(limit)
        if not notes:
            return "No notes saved yet."
        return "\n".join(
            f"#{note['id']} ({note['created_at']}): {note['content']}" for note in notes
        )

    def remember_fact(key: str, value: str) -> ToolResult:
        stored_key = memory.remember_fact(key, value)
        return ToolResult(ResultStatus.DONE, f"Remembered '{stored_key}'.")

    def forget_fact(key: str) -> ToolResult:
        removed = memory.forget_fact(key)
        if not removed:
            return ToolResult(ResultStatus.FAILED, f"No fact named '{key}'.")
        return ToolResult(ResultStatus.DONE, f"Forgot '{key}'.")

    def list_memory(limit: int = 20) -> str:
        try:
            limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            limit = 20

        facts = memory.list_facts(limit)
        if not facts:
            return "No core facts stored yet."
        return "\n".join(
            f"- {fact['key']}: {fact['value']} (updated {fact['updated_at']})"
            for fact in facts
        )

    def recall_memory(query: str, limit: int = 8) -> str:
        query = query.strip()
        if not query:
            raise ValueError("query cannot be empty")

        try:
            limit = max(1, min(int(limit), 20))
        except (TypeError, ValueError):
            limit = 8

        facts = memory.search_facts(query, limit)
        notes = memory.search_notes(query, limit)
        messages = memory.search_messages(query, limit)

        sections: list[str] = []
        if facts:
            sections.append(
                "Facts:\n"
                + "\n".join(
                    f"- {fact['key']}: {fact['value']} (updated {fact['updated_at']})"
                    for fact in facts
                )
            )
        if notes:
            sections.append(
                "Notes:\n"
                + "\n".join(
                    f"#{note['id']} ({note['created_at']}): {note['content']}" for note in notes
                )
            )
        if messages:
            sections.append(
                "Past messages:\n"
                + "\n".join(
                    f"[{message['created_at']}] {message['role']}: {message['content']}"
                    for message in messages
                )
            )

        return "\n\n".join(sections) if sections else f"No memories found for '{query}'."

    return [
        Tool(
            name="save_note",
            description="Save a general note for later. Use remember_fact for durable facts.",
            parameters={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "The note content."}
                },
                "required": ["content"],
            },
            permission=Permission.SAFE,
            func=save_note,
        ),
        Tool(
            name="list_notes",
            description="List recently saved notes, newest first.",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "How many notes to return (default 10).",
                    }
                },
            },
            permission=Permission.SAFE,
            func=list_notes,
        ),
        Tool(
            name="remember_fact",
            description=(
                "Store a durable fact about the user, such as a name, preference, "
                "project, or recurring detail. Reusing a key updates it."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "Short stable key, such as favorite_editor.",
                    },
                    "value": {
                        "type": "string",
                        "description": "The fact to remember.",
                    },
                },
                "required": ["key", "value"],
            },
            permission=Permission.SAFE,
            func=remember_fact,
        ),
        Tool(
            name="forget_fact",
            description="Delete a stored fact by its key.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "The fact key to delete."}
                },
                "required": ["key"],
            },
            permission=Permission.CONFIRM,
            func=forget_fact,
        ),
        Tool(
            name="list_memory",
            description="List stored core facts about the user.",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Maximum facts to return (default 20).",
                    }
                },
            },
            permission=Permission.SAFE,
            func=list_memory,
        ),
        Tool(
            name="recall_memory",
            description="Search stored facts, saved notes, and past conversations.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The word or phrase to search for.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum results per source (default 8).",
                    },
                },
                "required": ["query"],
            },
            permission=Permission.SAFE,
            func=recall_memory,
        ),
    ]
