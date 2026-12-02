from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.task import Task
from app.domain.models.task_time_block import TaskTimeBlock

from app.repositories.protocol.task_time_block_protocol import TaskBlockStore


class TaskTimeBlockRepository(TaskBlockStore):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, task_time_block: TaskTimeBlock) -> None:
        self.session.add(task_time_block)

    async def get_with_task(self, block_id: UUID, user_id: UUID) -> tuple[TaskTimeBlock, Task] | None:
        statement = select(TaskTimeBlock, Task).join(Task).where(
            TaskTimeBlock.id == block_id,
            Task.user_id == user_id,
        )
        row = (await self.session.execute(statement)).first()
        if row is None:
            return None
        block, task = row
        return block, task

    async def list_overlapping(
        self, user_id: UUID, start: datetime, end: datetime,
    ) -> list[tuple[TaskTimeBlock, Task]]:
        statement = select(TaskTimeBlock, Task).join(Task).where(
            Task.user_id == user_id,
            TaskTimeBlock.status.in_(("scheduled", "completed")),
            TaskTimeBlock.start_at < end,
            TaskTimeBlock.end_at > start,
        ).order_by(TaskTimeBlock.start_at, TaskTimeBlock.id)
        return [(block, task) for block, task in (await self.session.execute(statement)).all()]

    def _owned_block_ids(self, user_id: UUID):
        return (
            select(TaskTimeBlock.id)
            .join(Task, Task.id == TaskTimeBlock.task_id)
            .where(Task.user_id == user_id)
        )

    async def has_scheduled_block(
        self, task_id: UUID, user_id: UUID
    ) -> bool:
        stmt = (
            select(TaskTimeBlock.id)
            .where(
                TaskTimeBlock.id.in_(self._owned_block_ids(user_id)),
                TaskTimeBlock.task_id == task_id,
                TaskTimeBlock.status == "scheduled",
            )
            .limit(1)
        )

        result = await self.session.scalar(stmt)
        return result is not None

    async def list_by_task_id(
        self,
        task_id: UUID,
        user_id: UUID,
    ) -> list[TaskTimeBlock]:
        stmt = (
            select(TaskTimeBlock)
            .where(
                TaskTimeBlock.id.in_(self._owned_block_ids(user_id)),
                TaskTimeBlock.task_id == task_id,
            )
            .order_by(
                TaskTimeBlock.start_at.asc(),
                TaskTimeBlock.id.asc(),
            )
        )
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def patch_status(
        self,
        block_ids: list[UUID],
        status: str,
        user_id: UUID,
    ) -> None:
        if not block_ids:
            return

        stmt = (
            update(TaskTimeBlock)
            .where(
                TaskTimeBlock.id.in_(block_ids),
                TaskTimeBlock.id.in_(self._owned_block_ids(user_id)),
            )
            .values(status=status)
        )
        await self.session.execute(stmt)
