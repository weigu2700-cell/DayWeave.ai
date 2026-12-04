from datetime import datetime, timezone

from app.modules.planning.domain.engine.models import SchedulingTask, TaskInput


def priority_key(task: TaskInput) -> tuple[int, datetime, int]:
    deadline = task.deadline_at or datetime.max.replace(tzinfo=timezone.utc)
    return -task.priority, deadline, task.task_id.int


def scheduling_priority_key(task: SchedulingTask) -> tuple[bool, datetime, int, bool, datetime, datetime, int]:
    latest = datetime.max.replace(tzinfo=timezone.utc)
    return (
        task.deadline_at is None, task.deadline_at or latest,
        -task.priority,
        task.preferred_end_at is None, task.preferred_end_at or latest,
        task.created_at,
        task.task_id.int,
    )
