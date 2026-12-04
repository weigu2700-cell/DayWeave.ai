from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ScheduleConflictError, TaskNotFoundError
from app.infrastructure.database.models import TaskTimeBlock
from app.modules.planning.infrastructure.occupancy_repository import OccupancyRepository
from app.modules.tasks.infrastructure.task_repository import TaskRepository
from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
from app.modules.identity.infrastructure.user_repository import UserRepository
from app.modules.planning.domain.engine.constraints import find_earliest_slot
from app.modules.planning.domain.engine.intervals import find_free_slots
from app.modules.planning.domain.engine.models import (
    ExistingBlock,
    SchedulingInput,
    SchedulingTask,
    TimeRange,
)
from app.modules.planning.domain.engine.planner import plan_schedule
from app.modules.planning.schema.scheduling_models import (
    AutoSchedulingRequest,
    AutoSchedulingResult,
)
from app.modules.planning.application.scheduling_protocol import SchedulingOperations

from app.modules.planning.application.scheduling_snapshot import existing_block, scheduling_task


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SchedulingService(SchedulingOperations):
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserRepository,
        tasks: TaskRepository,
        occupancy: OccupancyRepository,
        blocks: TaskTimeBlockRepository,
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

    async def auto_schedule_tasks(
        self,
        *,
        user_id: UUID,
        task_ids: tuple[UUID, ...],
        planning_request: AutoSchedulingRequest,
    ) -> AutoSchedulingResult:
        unique_ids = tuple(dict.fromkeys(task_ids))

        async with self.session.begin():
            # 用户行锁是所有同用户排程写入的串行化点，必须先取得。
            if await self.user_repository.get_user_by_id_for_update(user_id) is None:
                raise TaskNotFoundError("用户不存在")

            tasks: list[SchedulingTask] = []
            existing_blocks: list[ExistingBlock] = []
            for task_id in unique_ids:
                task = await self.task_repository.get_by_id(task_id, user_id)
                if task is None:
                    raise TaskNotFoundError("未找到相关任务")

                tasks.append(scheduling_task(task))
                existing_blocks.extend(
                    existing_block(block)
                    for block in await self.task_time_block_repository.list_by_task_id(task_id, user_id)
                )

            window = planning_request.window
            occupied = await self.occupancy_repository.get_occupied_intervals(
                user_id, window.start_at, window.end_at
            )
            calendar_busy = tuple(
                TimeRange(start, end) for start, end in occupied
            )

            try:
                plan = plan_schedule(
                    SchedulingInput(
                        now=_utc_now(),
                        window=window,
                        availability=planning_request.availability,
                        tasks=tuple(tasks),
                        calendar_busy=calendar_busy,
                        existing_blocks=tuple(existing_blocks),
                        policy=planning_request.policy,
                    )
                )
            except ValueError as exc:
                raise ScheduleConflictError("当前任务或占用快照不支持自动排程") from exc

            persisted: list[TaskTimeBlock] = []
            for block in plan.blocks:
                task_time_block = TaskTimeBlock(
                    task_id=block.task_id,
                    start_at=block.start_at,
                    end_at=block.end_at,
                    status="scheduled",
                    is_locked=False,
                )
                self.task_time_block_repository.add(task_time_block)
                persisted.append(task_time_block)
            await self.session.flush()

        return AutoSchedulingResult(
            plan=plan,
            persisted_block_ids=tuple(block.id for block in persisted),
        )
