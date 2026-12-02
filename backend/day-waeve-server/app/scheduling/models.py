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


TaskStatus = Literal["pending", "in_progress", "completed", "cancelled"]
BlockStatus = Literal["scheduled", "completed", "cancelled"]
Coverage = Literal["complete", "partial", "unscheduled", "needs_confirmation", "terminal"]
Reason = Literal[
    "unconfirmed_execution",
    "terminal_task",
    "incompatible_reservation",
    "no_contiguous_slot",
    "insufficient_capacity",
]


@dataclass(frozen=True, slots=True)
class TimeRange:
    start_at: datetime
    end_at: datetime


@dataclass(frozen=True, slots=True)
class SchedulingTask:
    task_id: UUID
    estimated_minutes: int
    created_at: datetime
    allow_split: bool
    priority: int = 2
    status: TaskStatus = "pending"
    earliest_start_at: datetime | None = None
    deadline_at: datetime | None = None
    preferred_end_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ExistingBlock:
    task_id: UUID
    time_range: TimeRange
    status: BlockStatus


@dataclass(frozen=True, slots=True)
class SchedulingPolicy:
    min_block_minutes: int = 30


@dataclass(frozen=True, slots=True)
class SchedulingInput:
    now: datetime
    window: TimeRange
    availability: tuple[TimeRange, ...]
    tasks: tuple[SchedulingTask, ...]
    calendar_busy: tuple[TimeRange, ...] = ()
    existing_blocks: tuple[ExistingBlock, ...] = ()
    policy: SchedulingPolicy = SchedulingPolicy()

    def __post_init__(self) -> None:
        # 防止调用方传入可变序列后再修改快照。
        object.__setattr__(self, "availability", tuple(self.availability))
        object.__setattr__(self, "tasks", tuple(self.tasks))
        object.__setattr__(self, "calendar_busy", tuple(self.calendar_busy))
        object.__setattr__(self, "existing_blocks", tuple(self.existing_blocks))


@dataclass(frozen=True, slots=True)
class PlannedBlock:
    task_id: UUID
    start_at: datetime
    end_at: datetime


@dataclass(frozen=True, slots=True)
class TaskSchedulingSummary:
    task_id: UUID
    completed_minutes: int
    reserved_minutes: int
    allocated_minutes: int
    unallocated_minutes: int | None
    coverage: Coverage
    reason: Reason | None = None


@dataclass(frozen=True, slots=True)
class SchedulingPlan:
    blocks: tuple[PlannedBlock, ...]
    summaries: tuple[TaskSchedulingSummary, ...]
