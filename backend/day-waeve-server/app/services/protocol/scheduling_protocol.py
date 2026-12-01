from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.models.task_time_block import TaskTimeBlock


class SchedulingOperations(Protocol):
    async def schedule_task(
        self, task_id: UUID, user_id: UUID, window_start: datetime, window_end: datetime,
    ) -> TaskTimeBlock | None: ...
