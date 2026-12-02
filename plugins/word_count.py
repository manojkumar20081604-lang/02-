from tools.registry import Permission, Tool


def word_count(text: str) -> str:
    words = [word for word in text.split() if word.strip()]
    return f"{len(words)} words, {len(text)} characters."


def tools() -> list[Tool]:
    return [
        Tool(
            name="word_count",
            description="Count the words and characters in a piece of text.",
            parameters={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The text to count."}
                },
                "required": ["text"],
            },
            permission=Permission.SAFE,
            func=word_count,
        )
    ]
