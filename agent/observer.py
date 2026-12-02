from dataclasses import dataclass, field
from typing import Any


@dataclass
class Observation:
    index: int
    goal: str
    status: str
    attempts: int
    output: str
    events: list[dict[str, Any]] = field(default_factory=list)


class Observer:
    def __init__(self) -> None:
        self.observations: list[Observation] = []
        self.task_status = "running"

    def record(
        self,
        index: int,
        goal: str,
        status: str,
        attempts: int,
        output: str,
        events: list[dict[str, Any]],
    ) -> Observation:
        observation = Observation(
            index=index,
            goal=goal,
            status=status,
            attempts=attempts,
            output=output,
            events=events,
        )
        self.observations.append(observation)
        return observation
