
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.task import Task
from app.domain.models.task_time_block import TaskTimeBlock
from app.domain.models.calendar_event import CalendarEvent

from app.repositories.protocol.agenda_protocol import AgendaReader


class AgendaRepository(AgendaReader):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_task_blocks(
        self,user_id: UUID,
        window_start: datetime, window_end: datetime,
    ) -> list[tuple[TaskTimeBlock, str, UUID, str]]:
        stmt = (
            select(TaskTimeBlock, Task.title, Task.id, Task.status)
            .join(
                Task,
                TaskTimeBlock.task_id == Task.id,
            )
            .where(
                Task.user_id == user_id,
                Task.status != "cancelled",
                TaskTimeBlock.status != "cancelled",
                TaskTimeBlock.start_at < window_end,
                TaskTimeBlock.end_at > window_start,
            )
            .order_by(
                TaskTimeBlock.start_at.asc(),
                TaskTimeBlock.id.asc(),
            )
        )

        result = await self.session.execute(stmt)

        return [
            (block, title, task_id, task_status)
            for block, title, task_id, task_status in result.all()
        ]

    async def list_calendar_events(
        self,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
    ) -> list[CalendarEvent]:
        stmt = (
            select(CalendarEvent)
            .where(
                CalendarEvent.user_id == user_id,
                CalendarEvent.is_deleted.is_(False),
                CalendarEvent.start_at < window_end,
                CalendarEvent.end_at > window_start,
            )
            .order_by(
                CalendarEvent.start_at.asc(),
                CalendarEvent.id.asc(),
            )
        )

        result = await self.session.scalars(stmt)
        return list(result.all())


