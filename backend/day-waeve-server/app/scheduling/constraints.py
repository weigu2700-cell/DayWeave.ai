from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Protocol


class TaskConstraints(Protocol):
    @property
    def allow_split(self) -> bool: ...

    @property
    def earliest_start_at(self) -> datetime | None: ...

    @property
    def deadline_at(self) -> datetime | None: ...

    @property
    def estimated_minutes(self) -> int: ...


class ScheduleBlock(Protocol):
    @property
    def start_at(self) -> datetime: ...

    @property
    def end_at(self) -> datetime: ...

    @property
    def status(self) -> str: ...


def find_earliest_slot(
    free_slots: list[tuple[datetime, datetime]],
    estimated_minutes: int,
    earliest_start_at: datetime | None = None,
    deadline_at: datetime | None = None,
) -> tuple[datetime, datetime] | None:

    if estimated_minutes <= 0:
        raise ValueError("预计时长必须大于 0")

    duration = timedelta(minutes=estimated_minutes)

    for free_start, free_end in free_slots:
        candidate_start = free_start

        if earliest_start_at is not None:
            candidate_start = max(free_start, earliest_start_at)

        candidate_end = candidate_start + duration

        if candidate_end > free_end:
            continue

        if deadline_at is not None and candidate_end > deadline_at:
            continue

        return candidate_start, candidate_end
    return None


def is_schedule_valid(task: TaskConstraints, blocks: Sequence[ScheduleBlock]) -> bool:
    valid_blocks = [
        block for block in blocks
        if block.status != "cancelled"
    ]

    if not valid_blocks:
        return True

    if not task.allow_split and len(valid_blocks) > 1:
        return False

    total = timedelta()
    for block in valid_blocks:
        if block.end_at <= block.start_at:
            return False

        if (
            task.earliest_start_at is not None
            and block.start_at < task.earliest_start_at
        ):
            return False

        if (
            task.deadline_at is not None
            and block.end_at > task.deadline_at
        ):
            return False

        total += block.end_at - block.start_at

    return total == timedelta(minutes=task.estimated_minutes)
