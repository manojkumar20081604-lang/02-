import calendar
import calendar
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from config import settings
from routines.quiet_hours import parse_hhmm

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}


def local_zone():
    try:
        return ZoneInfo(settings.timezone)
    except Exception:
        return datetime.now().astimezone().tzinfo


def now_local() -> datetime:
    return datetime.now(local_zone())


def to_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def from_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _once(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip())
    zone = local_zone()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(zone)


def _clock(value: str) -> time:
    return parse_hhmm(value)


def _weekly(value: str) -> tuple[int, time]:
    parts = value.strip().split()
    if len(parts) != 2:
        raise ValueError("Use 'Friday 17:00'")
    weekday = WEEKDAYS.get(parts[0].lower())
    if weekday is None:
        raise ValueError("Use a weekday name")
    return weekday, _clock(parts[1])


def _monthly(value: str) -> tuple[int, time]:
    parts = value.strip().split()
    if len(parts) != 2:
        raise ValueError("Use '1 09:00'")
    try:
        day = int(parts[0])
    except ValueError as exc:
        raise ValueError("Use '1 09:00'") from exc
    if not 1 <= day <= 28:
        raise ValueError("Monthly day must be 1-28")
    return day, _clock(parts[1])


def _add_month(value: datetime) -> datetime:
    year = value.year + (1 if value.month == 12 else 0)
    month = 1 if value.month == 12 else value.month + 1
    # Clamp day to last day of month (e.g., Jan 31 -> Feb 28)
    last_day = calendar.monthrange(year, month)[1]
    day = min(value.day, last_day)
    return value.replace(year=year, month=month, day=day)


def next_run(schedule: str, when_value: str, after: datetime) -> datetime | None:
    zone = local_zone()
    after = after.astimezone(zone)
    if schedule == "once":
        return None
    if schedule == "startup":
        return None
    if schedule == "interval":
        try:
            minutes = int(when_value.strip())
        except ValueError as exc:
            raise ValueError("Interval must be minutes") from exc
        if minutes < 1:
            raise ValueError("Interval must be at least 1 minute")
        return after + timedelta(minutes=minutes)
    if schedule == "idle":
        try:
            minutes = int(when_value.strip())
        except ValueError as exc:
            raise ValueError("Idle delay must be minutes") from exc
        if minutes < 1:
            raise ValueError("Idle delay must be at least 1 minute")
        return after + timedelta(minutes=minutes)
    if schedule == "daily":
        clock = _clock(when_value)
        candidate = datetime.combine(after.date(), clock, tzinfo=zone)
        if candidate <= after:
            candidate += timedelta(days=1)
        return candidate
    if schedule == "weekly":
        weekday, clock = _weekly(when_value)
        days = (weekday - after.weekday()) % 7
        candidate = datetime.combine(
            after.date() + timedelta(days=days), clock, tzinfo=zone
        )
        if candidate <= after:
            candidate += timedelta(days=7)
        return candidate
    if schedule == "monthly":
        day, clock = _monthly(when_value)
        candidate = datetime.combine(
            after.date().replace(day=day), clock, tzinfo=zone
        )
        if candidate <= after:
            candidate = datetime.combine(
                _add_month(after).date().replace(day=day), clock, tzinfo=zone
            )
        return candidate
    raise ValueError("Unknown schedule")


def first_run(
    schedule: str,
    when_value: str,
    now: datetime | None = None,
) -> datetime:
    current = (now or now_local()).astimezone(local_zone())
    if schedule == "once":
        return _once(when_value)
    if schedule == "startup":
        return current
    candidate = next_run(schedule, when_value, current)
    if candidate is None:
        raise ValueError("Schedule has no next run")
    return candidate


def describe(schedule: str, when_value: str) -> str:
    if schedule == "startup":
        return "at startup"
    if schedule == "once":
        return f"once at {when_value}"
    if schedule == "interval":
        return f"every {when_value} minutes"
    if schedule == "idle":
        return f"after {when_value} minutes idle"
    if schedule == "daily":
        return f"daily at {when_value}"
    if schedule == "weekly":
        return f"weekly on {when_value}"
    if schedule == "monthly":
        return f"monthly on {when_value}"
    return f"{schedule} {when_value}".strip()


def display_utc(value: str | None) -> str:
    if not value:
        return "-"
    try:
        return from_utc(value).astimezone(local_zone()).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value
