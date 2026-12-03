from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from typing import Callable

from config import settings
from routines import schedule
from routines.quiet_hours import in_quiet_hours

GRACE = {
    "reminder": timedelta(hours=2),
    "instruction": timedelta(minutes=45),
    "task": timedelta(hours=6),
}


class RoutineScheduler:
    def __init__(
        self,
        memory,
        on_event: Callable[[dict], None] | None = None,
        tick_seconds: int = 15,
        now_func: Callable[[], datetime] | None = None,
        quiet_func: Callable[[datetime], bool] | None = None,
    ) -> None:
        self.memory = memory
        self.on_event = on_event or (lambda event: None)
        self.tick_seconds = max(1, tick_seconds)
        self._now = now_func or (lambda: datetime.now(timezone.utc))
        self._quiet = quiet_func or self._default_quiet
        self._stop = Event()
        self._thread: Thread | None = None
        self._startup_fired: set[int] = set()

    @staticmethod
    def _default_quiet(now: datetime) -> bool:
        return in_quiet_hours(
            now,
            settings.quiet_hours_start,
            settings.quiet_hours_end,
            settings.quiet_hours_enabled,
        )

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(
            target=self._loop,
            name="routine-scheduler",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def mark_activity(self) -> None:
        now = self._now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        local_now = now.astimezone(schedule.local_zone())
        for routine in self.memory.list_routines(include_disabled=False):
            if routine.get("schedule") != "idle":
                continue
            try:
                following = schedule.next_run(
                    "idle",
                    routine.get("when_value", ""),
                    local_now,
                )
            except ValueError:
                continue
            if following is None:
                continue
            self.memory.update_routine(
                int(routine["id"]),
                next_run=schedule.to_utc(following),
            )

    def tick(self) -> None:
        now = self._now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        now = now.astimezone(timezone.utc)

        for routine in self.memory.list_routines(include_disabled=False):
            if routine["schedule"] == "startup":
                routine_id = int(routine["id"])
                if routine_id in self._startup_fired:
                    continue
                self._startup_fired.add(routine_id)
                self._fire(routine, now, now, startup=True)
                continue

            next_run = routine.get("next_run")
            if not next_run:
                continue
            try:
                due = schedule.from_utc(next_run)
            except ValueError:
                continue
            if due > now:
                continue
            self._fire(routine, due, now)

    def _fire(
        self,
        routine: dict,
        due: datetime,
        now: datetime,
        startup: bool = False,
    ) -> None:
        action = routine.get("action", "reminder")
        grace = GRACE.get(action, GRACE["reminder"])
        local_now = now.astimezone(schedule.local_zone())
        late = now - due

        if not startup and late > grace:
            self._advance(routine, local_now, now)
            self._emit(
                {
                    "type": "routine_skipped",
                    "id": routine.get("id"),
                    "name": routine.get("name", ""),
                    "action": action,
                    "payload": routine.get("payload", ""),
                    "reason": f"missed by {int(late.total_seconds())} seconds",
                    "at": now.isoformat(timespec="seconds"),
                }
            )
            return

        self._emit(
            {
                "type": "routine",
                "id": routine.get("id"),
                "name": routine.get("name", ""),
                "action": action,
                "payload": routine.get("payload", ""),
                "quiet": self._quiet(local_now),
                "due": due.isoformat(timespec="seconds"),
                "at": now.isoformat(timespec="seconds"),
            }
        )
        self._advance(routine, local_now, now)

    def _advance(self, routine: dict, local_now: datetime, now: datetime) -> None:
        routine_id = int(routine["id"])
        name = routine.get("schedule", "")
        when_value = routine.get("when_value", "")
        stamp = now.astimezone(timezone.utc).isoformat(timespec="seconds")

        if name == "once":
            self.memory.update_routine(
                routine_id,
                enabled=False,
                last_run=stamp,
                clear_next_run=True,
            )
            return
        if name == "startup":
            self.memory.update_routine(
                routine_id,
                last_run=stamp,
                clear_next_run=True,
            )
            return

        following = schedule.next_run(name, when_value, local_now)
        if following is None:
            self.memory.update_routine(
                routine_id,
                last_run=stamp,
                clear_next_run=True,
            )
            return
        self.memory.update_routine(
            routine_id,
            next_run=schedule.to_utc(following),
            last_run=stamp,
        )

    def _emit(self, event: dict) -> None:
        try:
            self.on_event(event)
        except Exception:
            pass

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                self._emit(
                    {
                        "type": "routine_error",
                        "message": str(exc),
                    }
                )
            self._stop.wait(self.tick_seconds)
