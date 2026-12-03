from __future__ import annotations

CLIPBOARD_ACTIONS = ("Translate", "Summarise", "Explain", "Fix")

INSTRUCTIONS = {
    "Translate": (
        "Translate the clipboard text into English. Keep names, code, and "
        "formatting intact. If it is already English, say so and offer a clearer "
        "version."
    ),
    "Summarise": (
        "Summarise the clipboard text in a few short bullet points. Preserve "
        "important numbers and caveats."
    ),
    "Explain": (
        "Explain the clipboard text clearly and simply. Define unfamiliar terms "
        "and call out assumptions."
    ),
    "Fix": (
        "Fix spelling, grammar, and clarity in the clipboard text. Return the "
        "corrected text first, then list the main changes briefly."
    ),
}


def clipboard_prompt(action: str, text: str) -> str:
    instruction = INSTRUCTIONS.get(action)
    if instruction is None:
        raise ValueError(f"Unknown clipboard action: {action}")
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("The clipboard is empty.")
    return f"{instruction}\n\nClipboard text:\n```\n{cleaned}\n```"
