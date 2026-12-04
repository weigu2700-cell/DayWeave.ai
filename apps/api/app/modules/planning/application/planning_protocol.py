from typing import Protocol
from uuid import UUID

from app.modules.planning.infrastructure.calendar_event import CalendarEvent
from app.modules.tasks.infrastructure.task import Task
from app.modules.planning.infrastructure.task_time_block import TaskTimeBlock
from app.modules.planning.application.planning_schemas import (
    CalendarEventCreate, CalendarEventReplanRequest, CalendarEventReplanResponse,
    CalendarEventUpdate, TimeRange,
)


class PlanningOperations(Protocol):
    async def create_event(self, user_id: UUID, data: CalendarEventCreate) -> CalendarEvent: ...

    async def create_event_with_replanning(
        self, user_id: UUID, data: CalendarEventReplanRequest,
    ) -> CalendarEventReplanResponse: ...

    async def get_event(self, event_id: UUID, user_id: UUID) -> CalendarEvent: ...

    async def update_event(
        self, event_id: UUID, user_id: UUID, data: CalendarEventUpdate,
    ) -> CalendarEvent: ...

    async def delete_event(self, event_id: UUID, user_id: UUID) -> None: ...

    async def get_block(self, block_id: UUID, user_id: UUID) -> tuple[TaskTimeBlock, Task]: ...

    async def move_block(self, block_id: UUID, user_id: UUID, data: TimeRange) -> TaskTimeBlock: ...

    async def cancel_block(self, block_id: UUID, user_id: UUID) -> TaskTimeBlock: ...
