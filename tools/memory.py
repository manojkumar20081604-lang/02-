from __future__ import annotations

from typing import Any

from tools.registry import Permission, Tool


def memory_tools(memory: Any) -> list[Tool]:
    semantic = getattr(memory, "semantic_memory", None)
    if semantic is None:
        return []

    def semantic_search(query: str, top_k: int | None = None) -> str:
        if not query or not query.strip():
            return "Query cannot be empty."
        limit = int(top_k) if top_k is not None else 5
        limit = max(1, min(limit, 50))
        results = semantic.search(query.strip(), top_k=limit)
        if not results:
            return "No semantic matches."
        lines = [
            f"- {result.key}: {result.value} (score {result.score:.2f})"
            for result in results
        ]
        return "Semantic matches:\n" + "\n".join(lines)

    return [
        Tool(
            name="semantic_search",
            description=(
                "Search remembered facts semantically. Returns keys, values, and "
                "relevance scores for the most similar stored facts."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Text to search for in remembered facts.",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Maximum number of matches to return (1-50).",
                        "minimum": 1,
                        "maximum": 20,
                    },
                },
                "required": ["query"],
            },
            permission=Permission.SAFE,
            func=semantic_search,
        )
    ]
