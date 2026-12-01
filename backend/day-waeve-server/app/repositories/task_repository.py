from sqlalchemy import select, update
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.task import Task
from app.domain.models.task_time_block import TaskTimeBlock

from app.repositories.protocol.task_protocol import TaskStore


class TaskRepository(TaskStore):
    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, task: Task) -> None:
        self.session.add(task)

    async def get_by_id(self, task_id: UUID, user_id: UUID) -> Task | None:
        stmt = select(Task).where(
            Task.id == task_id,
            Task.user_id == user_id,
        )
        return await self.session.scalar(stmt)

    async def list_by_user_id(self, user_id: UUID) -> list[Task]:
        stmt = (
            select(Task)
            .where(Task.user_id == user_id)
            .order_by(Task.created_at.desc(), Task.id.desc())
        )

        result = await self.session.scalars(stmt)
        return list(result.all())

    async def patch(self, task: Task,user_id:UUID, status: str) -> Task:
        stmt = (
            update(Task)
            .where(Task.id == task.id, Task.user_id == user_id)
            .values(status=status)
            .returning(Task)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()


    async def update(self, task: Task, change: dict, user_id: UUID) -> Task:
        stmt = (update(Task)
                .where(Task.id == task.id, Task.user_id == user_id)
                .values(change)
                .returning(Task)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one()


    async def list_with_schedule(self, user_id: UUID) -> list[tuple[Task, UUID | None]]:
        # Select one active block across all dates. Older data may contain several.
        active_block = (
            select(TaskTimeBlock.id)
            .where(TaskTimeBlock.task_id == Task.id, TaskTimeBlock.status == "scheduled")
            .order_by(TaskTimeBlock.start_at, TaskTimeBlock.id)
            .limit(1)
            .scalar_subquery()
        )
        rows = await self.session.execute(
            select(Task, active_block)
            .where(Task.user_id == user_id)
            .order_by(Task.created_at.desc(), Task.id.desc())
        )
        return [(task, block_id) for task, block_id in rows]
