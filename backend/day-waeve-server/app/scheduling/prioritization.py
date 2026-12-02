from datetime import datetime, timezone

from app.scheduling.models import TaskInput


def priority_key(task: TaskInput) -> tuple[int, datetime, int]:
    deadline = task.deadline_at or datetime.max.replace(tzinfo=timezone.utc)
    return -task.priority, deadline, task.task_id.int
