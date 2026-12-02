from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import settings

TEMPLATE_PATH = Path(__file__).with_name("system_prompt.md")


def current_time() -> str:
    try:
        now = datetime.now(ZoneInfo(settings.timezone))
    except Exception:
        now = datetime.now()
    return now.strftime("%A, %d %B %Y, %I:%M %p")


def system_prompt(core_facts: str = "", memory_index: str = "") -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.format(
        assistant_name=settings.assistant_name,
        owner_name=settings.owner_name,
        current_time=current_time(),
        timezone=settings.timezone,
        core_facts=core_facts or "none",
        memory_index=memory_index or "none",
    )
