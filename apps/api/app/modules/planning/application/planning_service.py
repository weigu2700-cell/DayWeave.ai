from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TaskNotFoundError, ScheduleConflictError
from app.infrastructure.database.models import CalendarEvent, Task, TaskTimeBlock
from app.modules.planning.infrastructure.calendar_event_repository import CalendarEventRepository
from app.modules.planning.infrastructure.occupancy_repository import OccupancyRepository
from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
from app.modules.identity.infrastructure.user_repository import UserRepository
from app.modules.planning.application.planning_protocol import PlanningOperations
from app.modules.planning.application.planning_schemas import (
    CalendarEventCreate, CalendarEventReplanRequest, CalendarEventReplanResponse,
    CalendarEventResponse, CalendarEventUpdate, ReplannedTaskWorkload, TimeRange,
)

from app.modules.planning.domain.engine.models import SchedulingInput, SchedulingPlan, TimeRange as PlanningRange
from app.modules.planning.domain.engine.planner import plan_schedule
from app.modules.planning.application.scheduling_snapshot import existing_block, scheduling_task


class PlanningService(PlanningOperations):
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserRepository,
        events: CalendarEventRepository,
        occupancy: OccupancyRepository,
        blocks: TaskTimeBlockRepository,
    ) -> None:
        self.session = session
        self.calendar_event_repository = events
        self.task_time_block_repository = blocks
        self.user_repository = users
        self.occupancy_repository = occupancy

    async def _lock_user(self, user_id: UUID) -> None:
        if await self.user_repository.get_user_by_id_for_update(user_id) is None:
            raise TaskNotFoundError("用户不存在")

    async def _ensure_free_interval(
        self,
        user_id: UUID,
        start: datetime,
        end: datetime,
        *,
        event_id: UUID | None = None,
        block_id: UUID | None = None,
    ) -> None:
        if end <= start:
            raise ScheduleConflictError("结束时间必须晚于开始时间")
        occupied = await self.occupancy_repository.get_occupied_intervals(
            user_id, start, end, exclude_event_id=event_id, exclude_block_id=block_id,
        )
        if occupied:
            raise ScheduleConflictError("该时段已有安排，请选择其他时间；当前不会自动重排")

    async def get_event(self, event_id: UUID, user_id: UUID) -> CalendarEvent:
        event = await self.calendar_event_repository.get_active(event_id, user_id)
        if event is None:
            raise TaskNotFoundError("日历事件不存在")
        return event

    async def create_event(self, user_id: UUID, data: CalendarEventCreate) -> CalendarEvent:
        async with self.session.begin():
            await self._lock_user(user_id)
            await self._ensure_free_interval(user_id, data.start_at, data.end_at)
            event = CalendarEvent(user_id=user_id, **data.model_dump())
            self.calendar_event_repository.add(event)
            await self.session.flush()
            return event

    async def create_event_with_replanning(
        self, user_id: UUID, data: CalendarEventReplanRequest,
    ) -> CalendarEventReplanResponse:
        event_data = data.event
        async with self.session.begin():
            await self._lock_user(user_id)
            conflicts = await self.task_time_block_repository.list_overlapping(
                user_id, event_data.start_at, event_data.end_at,
            )
            now = datetime.now(timezone.utc)
            if any(
                block.is_locked or block.status != "scheduled" or block.start_at <= now
                or task.status not in ("pending", "in_progress")
                for block, task in conflicts
            ):
                raise ScheduleConflictError("新日程与受保护的任务时间块冲突")

            displaced = tuple(block.id for block, _ in conflicts)
            if await self.occupancy_repository.get_occupied_intervals(
                user_id, event_data.start_at, event_data.end_at,
                exclude_block_ids=displaced, include_completed=True,
            ):
                raise ScheduleConflictError("新日程与已有固定日程冲突")

            plan = SchedulingPlan((), ())
            if displaced:
                tasks = {task.id: task for _, task in conflicts}
                displaced_ids = set(displaced)
                history = []
                for task_id in tasks:
                    history.extend(
                        existing_block(block)
                        for block in await self.task_time_block_repository.list_by_task_id(task_id, user_id)
                        if block.id not in displaced_ids
                    )
                busy = await self.occupancy_repository.get_occupied_intervals(
                    user_id, data.window.start_at, data.window.end_at,
                    exclude_block_ids=displaced, include_completed=True,
                )
                try:
                    plan = plan_schedule(SchedulingInput(
                        now=datetime.now(timezone.utc),
                        window=PlanningRange(data.window.start_at, data.window.end_at),
                        availability=tuple(PlanningRange(slot.start_at, slot.end_at) for slot in data.availability),
                        tasks=tuple(scheduling_task(task) for task in tasks.values()),
                        calendar_busy=tuple(PlanningRange(start, end) for start, end in busy)
                        + (PlanningRange(event_data.start_at, event_data.end_at),),
                        existing_blocks=tuple(history),
                    ))
                except ValueError as exc:
                    raise ScheduleConflictError("现有排程数据不支持自动重规划") from exc

            now = datetime.now(timezone.utc)
            if any(block.start_at <= now for block, _ in conflicts):
                raise ScheduleConflictError("受影响的时间块已开始，请重新选择时段")

            event = CalendarEvent(user_id=user_id, **event_data.model_dump())
            self.calendar_event_repository.add(event)
            # 保留原块作为取消历史，只有选定的替代结果才写入。
            for block, _ in conflicts:
                block.status = "cancelled"
            replacements = tuple(
                TaskTimeBlock(
                    task_id=block.task_id, start_at=block.start_at, end_at=block.end_at,
                    status="scheduled", is_locked=False,
                )
                for block in plan.blocks
            )
            for block in replacements:
                self.task_time_block_repository.add(block)
            await self.session.flush()
            return CalendarEventReplanResponse(
                event=CalendarEventResponse.model_validate(event),
                cancelled_block_ids=displaced,
                new_block_ids=tuple(block.id for block in replacements),
                workloads=tuple(ReplannedTaskWorkload.model_validate(summary) for summary in plan.summaries),
            )

    async def update_event(self, event_id: UUID, user_id: UUID, data: CalendarEventUpdate) -> CalendarEvent:
        async with self.session.begin():
            await self._lock_user(user_id)
            event = await self.get_event(event_id, user_id)
            changes = data.model_dump(exclude_unset=True)
            start, end = changes.get("start_at", event.start_at), changes.get("end_at", event.end_at)
            if (start, end) != (event.start_at, event.end_at):
                await self._ensure_free_interval(user_id, start, end, event_id=event.id)
            for key, value in changes.items():
                setattr(event, key, value)
            await self.session.flush()
            return event

    async def delete_event(self, event_id: UUID, user_id: UUID) -> None:
        async with self.session.begin():
            await self._lock_user(user_id)
            event = await self.get_event(event_id, user_id)
            event.is_deleted = True
            await self.session.flush()

    async def get_block(self, block_id: UUID, user_id: UUID) -> tuple[TaskTimeBlock, Task]:
        result = await self.task_time_block_repository.get_with_task(block_id, user_id)
        if result is None:
            raise TaskNotFoundError("排程时间块不存在")
        return result

    async def move_block(self, block_id: UUID, user_id: UUID, data: TimeRange) -> TaskTimeBlock:
        async with self.session.begin():
            await self._lock_user(user_id)
            block, task = await self.get_block(block_id, user_id)
            if task.status not in {"pending", "in_progress"} or block.status != "scheduled":
                raise ScheduleConflictError("当前任务或时间块状态不允许调整")
            now = datetime.now(timezone.utc)
            if block.start_at <= now or data.start_at <= now:
                raise ScheduleConflictError("不能调整已开始的排程，也不能移动到过去")
            if data.end_at - data.start_at != block.end_at - block.start_at:
                raise ScheduleConflictError("调整排程需保留原有时长；修改时长请编辑任务")
            if task.earliest_start_at and data.start_at < task.earliest_start_at:
                raise ScheduleConflictError("不能早于任务的最早开始时间")
            if task.deadline_at and data.end_at > task.deadline_at:
                raise ScheduleConflictError("不能晚于任务截止时间")
            await self._ensure_free_interval(user_id, data.start_at, data.end_at, block_id=block.id)
            block.start_at, block.end_at = data.start_at, data.end_at
            await self.session.flush()
            return block

    async def cancel_block(self, block_id: UUID, user_id: UUID) -> TaskTimeBlock:
        async with self.session.begin():
            await self._lock_user(user_id)
            block, _ = await self.get_block(block_id, user_id)
            if block.status == "cancelled":
                return block
            if block.status != "scheduled" or block.start_at <= datetime.now(timezone.utc):
                raise ScheduleConflictError("已开始或已完成的排程不能取消")
            block.status = "cancelled"
            await self.session.flush()
            return block
