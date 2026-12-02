
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    CalendarEvent,
    Task,
    TaskTimeBlock,
)

from app.repositories.protocol.occupancy_protocol import OccupancyReader


class OccupancyRepository(OccupancyReader):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_occupied_intervals(
        self,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
        *,
        exclude_event_id: UUID | None = None,
        exclude_block_id: UUID | None = None,
        exclude_block_ids: tuple[UUID, ...] = (),
        include_completed: bool = False,
    ) -> list[tuple[datetime, datetime]]:

        # 1. 查询日历事件
        event_stmt = select(
            CalendarEvent.start_at,
            CalendarEvent.end_at,
        ).where(
            CalendarEvent.user_id == user_id,
            CalendarEvent.is_deleted.is_(False),
            CalendarEvent.start_at < window_end,
            CalendarEvent.end_at > window_start,
        )

        if exclude_event_id is not None:
            event_stmt = event_stmt.where(CalendarEvent.id != exclude_event_id)

        event_rows = (
            await self.session.execute(event_stmt)
        ).all()

        # 2. 查询已安排的任务时间块
        block_stmt = (
            select(
                TaskTimeBlock.start_at,
                TaskTimeBlock.end_at,
            )
            .join(
                Task,
                Task.id == TaskTimeBlock.task_id,
            )
            .where(
                Task.user_id == user_id,
                TaskTimeBlock.start_at < window_end,
                TaskTimeBlock.end_at > window_start,
            )
        )

        if include_completed:
            block_stmt = block_stmt.where(TaskTimeBlock.status.in_(("scheduled", "completed")))
        else:
            block_stmt = block_stmt.where(Task.status != "cancelled", TaskTimeBlock.status == "scheduled")
        if exclude_block_id is not None:
            block_stmt = block_stmt.where(TaskTimeBlock.id != exclude_block_id)
        if exclude_block_ids:
            block_stmt = block_stmt.where(TaskTimeBlock.id.not_in(exclude_block_ids))

        block_rows = (
            await self.session.execute(block_stmt)
        ).all()

        # 3. 聚合两种占用
        return [
            (start, end)
            for start, end in [*event_rows, *block_rows]
        ]
