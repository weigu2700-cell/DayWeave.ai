from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.modules.tasks.application.task_schemas import TaskCreate
from app.modules.planning.application.scheduling_protocol import AutoSchedulingRequest, AutoSchedulingResult

TaskCreationState = Literal["created", "failed", "unknown", "not_attempted"]
SchedulingState = Literal["succeeded", "failed", "unknown", "not_attempted"]
BatchStatus = Literal["completed", "stopped_on_failure", "unknown"]


@dataclass(frozen=True, slots=True)
class CreateTaskCommand:
    """保留原始已验证参数与操作身份，供未知结果确认后重放。"""

    data: TaskCreate
    idempotency_key: UUID
    request_hash: str | None = None


@dataclass(frozen=True, slots=True)
class TaskCreationOutcome:
    command: CreateTaskCommand
    task_id: UUID | None
    state: TaskCreationState
    error: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CreateTasksAndScheduleRequest:
    user_id: UUID
    commands: tuple[CreateTaskCommand, ...]
    planning_request: AutoSchedulingRequest | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "commands", tuple(self.commands))


@dataclass(frozen=True, slots=True)
class CreateTasksAndScheduleResult:
    status: BatchStatus
    creations: tuple[TaskCreationOutcome, ...]
    scheduling: AutoSchedulingResult | None = None
    scheduling_state: SchedulingState = "not_attempted"
    detail: str | None = None
    scheduling_reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "creations", tuple(self.creations))
