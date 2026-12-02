from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TaskInput:
    task_id: UUID
    estimated_minutes: int
    priority: int = 2
    allow_split: bool = True
    earliest_start_at: datetime | None = None
    deadline_at: datetime | None = None
    preferred_end_at: datetime | None = None
    confirmed_minutes: int = 0
    history_confirmed: bool = True


@dataclass(frozen=True, slots=True)
class Reservation:
    start: datetime
    end: datetime
    # 设置 task_id 表示该时段已承诺给该任务，且尚未计入已确认完成量。
    task_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Allocation:
    task_id: UUID
    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class TaskPlan:
    task_id: UUID
    allocations: tuple[Allocation, ...]
    remaining_minutes: int | None
    status: Literal["complete", "partial", "unscheduled", "history_unconfirmed"]
