from typing import cast

from app.infrastructure.database.models import Task, TaskTimeBlock
from app.modules.planning.domain.engine.models import BlockStatus, ExistingBlock, SchedulingTask, TaskStatus, TimeRange


def scheduling_task(task: Task) -> SchedulingTask:
    return SchedulingTask(
        task_id=task.id,
        estimated_minutes=task.estimated_minutes,
        created_at=task.created_at,
        allow_split=task.allow_split,
        priority=task.priority,
        status=cast(TaskStatus, task.status),
        earliest_start_at=task.earliest_start_at,
        deadline_at=task.deadline_at,
        preferred_end_at=task.preferred_end_at,
    )


def existing_block(block: TaskTimeBlock) -> ExistingBlock:
    return ExistingBlock(
        task_id=block.task_id,
        time_range=TimeRange(block.start_at, block.end_at),
        status=cast(BlockStatus, block.status),
    )
