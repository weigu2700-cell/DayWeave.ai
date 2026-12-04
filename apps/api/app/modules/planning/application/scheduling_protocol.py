from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.planning.model.task_time_block import TaskTimeBlock
from app.modules.planning.schema.scheduling_models import (
    AutoSchedulingRequest,
    AutoSchedulingResult,
)


class SchedulingOperations(Protocol):

    async def schedule_task(
        self,
        task_id: UUID,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
    ) -> TaskTimeBlock | None: ...

    async def auto_schedule_tasks(
        self,
        *,
        user_id: UUID,
        task_ids: tuple[UUID, ...],
        planning_request: AutoSchedulingRequest,
    ) -> AutoSchedulingResult: ...
