from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.models.calendar_event import CalendarEvent
from app.domain.models.task_time_block import TaskTimeBlock


class AgendaReader(Protocol):
    async def list_task_blocks(
        self, user_id: UUID, window_start: datetime, window_end: datetime,
    ) -> list[tuple[TaskTimeBlock, str, UUID, str]]: ...

    async def list_calendar_events(
        self, user_id: UUID, window_start: datetime, window_end: datetime,
    ) -> list[CalendarEvent]: ...
