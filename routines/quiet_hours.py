from datetime import datetime, time

from config import settings


def parse_hhmm(value: str) -> time:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError("Use HH:MM")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError("Use HH:MM") from exc
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError("Use HH:MM")
    return time(hour=hour, minute=minute)


def in_quiet_hours(
    now: datetime,
    start: str,
    end: str,
    enabled: bool = True,
) -> bool:
    if not enabled:
        return False
    start_time = parse_hhmm(start)
    end_time = parse_hhmm(end)
    if start_time == end_time:
        return False
    current = now.time().replace(tzinfo=None)
    if start_time < end_time:
        return start_time <= current < end_time
    return current >= start_time or current < end_time


def is_quiet(now: datetime | None = None) -> bool:
    current = now or datetime.now()
    return in_quiet_hours(
        current,
        settings.quiet_hours_start,
        settings.quiet_hours_end,
        settings.quiet_hours_enabled,
    )
