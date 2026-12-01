from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ScheduleConflictError, TaskNotFoundError
from app.domain.models import TaskTimeBlock
from app.repositories.protocol.occupancy_protocol import OccupancyReader
from app.repositories.protocol.task_protocol import TaskStore
from app.repositories.protocol.task_time_block_protocol import TaskBlockStore
from app.repositories.protocol.user_protocol import UserLock
from app.scheduling.constraints import find_earliest_slot
from app.scheduling.intervals import find_free_slots
from app.services.protocol.scheduling_protocol import SchedulingOperations


class SchedulingService(SchedulingOperations):
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserLock,
        tasks: TaskStore,
        occupancy: OccupancyReader,
        blocks: TaskBlockStore,
    ) -> None:
        self.session = session
        self.user_repository = users
        self.task_repository = tasks
        self.occupancy_repository = occupancy
        self.task_time_block_repository = blocks

    async def schedule_task(
        self,
        task_id: UUID,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
    ) -> TaskTimeBlock | None:

        if window_start >= window_end:
            raise ValueError("排程窗口不合法")

        async with self.session.begin():
            if await self.user_repository.get_user_by_id_for_update(user_id) is None:
                raise TaskNotFoundError("用户不存在")

            task = await self.task_repository.get_by_id(task_id,user_id)
            if task is None:
                raise TaskNotFoundError("未找到相关任务")

            if task.status in ("completed", "cancelled"):
                raise ScheduleConflictError("任务已经完成或取消")

            has_block = await self.task_time_block_repository.has_scheduled_block(
                task.id, user_id
            )

            if has_block:
                raise ScheduleConflictError("该任务已经存在有效排程")

            occupancy_time = await self.occupancy_repository.get_occupied_intervals(
                user_id,
                window_start,
                window_end
            )

            available_time = find_free_slots(window_start,window_end,occupancy_time)

            earliest_slot = find_earliest_slot(
                available_time,
                task.estimated_minutes,
                task.earliest_start_at,
                task.deadline_at
            )
            if earliest_slot is None:
                return None
            start,end = earliest_slot
            task_time_block = TaskTimeBlock(
                task_id=task.id,
                start_at=start,
                end_at=end,
                status="scheduled",
            )
            self.task_time_block_repository.add(task_time_block)
            await self.session.flush()

        return task_time_block
