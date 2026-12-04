from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    InvalidTaskTimeError,
    ScheduleConflictError,
    TaskNotFoundError,
)
from app.infrastructure.database.models import Task
from app.modules.tasks.infrastructure.task_repository import TaskRepository
from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
from app.modules.identity.infrastructure.user_repository import UserRepository
from app.modules.tasks.application.task_schemas import (
    TaskConstraintsUpdateRequest,
    TaskConstraintsUpdateResponse,
    TaskCreate,
    TaskListItem,
    TaskResponse,
    TaskUpdateRequest,
)
from app.modules.planning.domain.engine.constraints import (
    is_schedule_valid,
)
from app.modules.tasks.application.task_create_request_protocol import TaskCreationRequests
from app.modules.tasks.application.task_protocol import TaskOperations


class TaskService(TaskOperations):
    def __init__(
        self,
        session: AsyncSession,
        *,
        users: UserRepository,
        tasks: TaskRepository,
        blocks: TaskTimeBlockRepository,
        creation_requests: TaskCreationRequests,
    ) -> None:
        self.session = session
        self.user_repository = users
        self.repository = tasks
        self.time_block_repository = blocks
        self.task_create_request_service = creation_requests

    async def _insert_task(
            self,
            data: TaskCreate,
            user_id: UUID,
    ) -> Task:

        if (
                data.earliest_start_at is not None
                and data.deadline_at is not None
                and data.deadline_at <= data.earliest_start_at
        ):
            raise InvalidTaskTimeError(
                "截止时间必须晚于最早开始时间"
            )

        if (
                data.earliest_start_at is not None
                and data.preferred_end_at is not None
                and data.preferred_end_at <= data.earliest_start_at
        ):
            raise InvalidTaskTimeError(
                "期望完成时间必须晚于最早开始时间"
            )

        task = Task(
            **data.model_dump(),
            user_id=user_id,
        )

        self.repository.add(task)
        await self.session.flush()

        return task

    async def create_task(
            self,
            data: TaskCreate,
            user_id: UUID,
    ) -> Task:

        async with self.session.begin():
            task = await self._insert_task(
                data=data,
                user_id=user_id,
            )

        return task

    async def create_task_idempotently(
            self,
            data: TaskCreate,
            user_id: UUID,
            idempotency_key: UUID,
            *,
            request_hash: str | None = None,
    ) -> dict[str, object]:
        async with self.session.begin():
            replay = await self.task_create_request_service.claim_or_replay(
                user_id=user_id,
                idempotency_key=idempotency_key,
                data=data,
                request_hash=request_hash,
            )
            if replay is not None:
                return replay

            task = await self._insert_task(data=data, user_id=user_id)
            return await self.task_create_request_service.save_task_result(
                user_id=user_id,
                idempotency_key=idempotency_key,
                task=task,
            )

    async def query_task(self, task_id: UUID, user_id: UUID) -> Task:
        task = await self.repository.get_by_id(task_id, user_id)
        if task is None:
            raise TaskNotFoundError("没有找到任务")
        return task

    async def list_tasks(self, user_id: UUID) -> list[Task]:
        return await self.repository.list_by_user_id(user_id)

    async def list_tasks_with_schedule(self, user_id: UUID) -> list[TaskListItem]:
        return [
            TaskListItem(**TaskResponse.model_validate(task).model_dump(), scheduled_block_id=block_id)
            for task, block_id in await self.repository.list_with_schedule(user_id)
        ]

    async def change_task_status(self, task_id: UUID, user_id: UUID, status: str) -> Task:
        async with self.session.begin():
            if await self.user_repository.get_user_by_id_for_update(user_id) is None:
                raise ValueError("用户不存在")

            task = await self.repository.get_by_id(task_id, user_id)
            if task is None:
                raise TaskNotFoundError("未找到对应任务")

            if status == "completed":
                return await self._complete_task(task, user_id)

            if task.status == status:
                return task

            allowed_transitions = {
                "in_progress": {"pending"},
                "cancelled": {"in_progress", "pending"},
            }
            if task.status not in allowed_transitions.get(status, set()):
                raise ScheduleConflictError("当前状态无法进行此操作")

            updated_task = await self.repository.patch(
                task, user_id, status
            )
            if status == "cancelled":
                await self._cancel_time_blocks(task.id, user_id)
            return updated_task

    async def _complete_task(self, task: Task, user_id: UUID) -> Task:
        if task.status == "cancelled":
            raise ScheduleConflictError("已取消的任务无法完成")

        if task.status == "completed":
            return task

        updated_task = await self.repository.patch(
            task, user_id, "completed"
        )
        await self._settle_time_blocks(task.id, user_id)
        return updated_task

    async def _settle_time_blocks(
        self, task_id: UUID, user_id: UUID
    ) -> None:
        blocks = await self.time_block_repository.list_by_task_id(
            task_id, user_id
        )
        now = datetime.now(timezone.utc)

        to_cancel: list[UUID] = []
        to_complete: list[UUID] = []

        for block in blocks:
            if block.status != "scheduled":
                continue

            if block.end_at <= now:
                continue

            if block.start_at > now:
                to_cancel.append(block.id)
            else:
                to_complete.append(block.id)

        await self.time_block_repository.patch_status(
            to_cancel, "cancelled", user_id
        )
        await self.time_block_repository.patch_status(
            to_complete, "completed", user_id
        )

    async def _cancel_time_blocks(
        self, task_id: UUID, user_id: UUID
    ) -> None:
        blocks = await self.time_block_repository.list_by_task_id(
            task_id, user_id
        )

        to_cancel = [
            block.id
            for block in blocks
            if block.status == "scheduled"
        ]
        await self.time_block_repository.patch_status(
            to_cancel, "cancelled", user_id
        )

    async def update_task_info(self, task_id: UUID, user_id: UUID, data: TaskUpdateRequest) -> Task:

        async with self.session.begin():

            if await self.user_repository.get_user_by_id_for_update(user_id) is None:
                raise ValueError("未找到相关用户")

            task = await self.repository.get_by_id(task_id,user_id)
            if task is None:
                raise TaskNotFoundError("未找到相关任务")

            if task.status not in {"pending", "in_progress"}:
                raise ScheduleConflictError(
                    "当前任务状态不允许编辑"
                )
            change = data.model_dump(exclude_unset=True)
            _validate_constraints(task, change)

            updated_task = await self.repository.update(
                task, change, user_id
            )

            return updated_task

    async def update_task_constraints(
        self, task_id: UUID, user_id: UUID, data: TaskConstraintsUpdateRequest
    ) -> TaskConstraintsUpdateResponse:
        return await self.edit_task(
            task_id, user_id,
            TaskUpdateRequest.model_validate(data.model_dump(exclude_unset=True)),
        )

    async def edit_task(
        self, task_id: UUID, user_id: UUID, data: TaskUpdateRequest
    ) -> TaskConstraintsUpdateResponse:
        # Basic information, constraints and block invalidation commit together.
        changes = data.model_dump(exclude_unset=True)

        async with self.session.begin():
            if await self.user_repository.get_user_by_id_for_update(user_id) is None:
                raise TaskNotFoundError("用户不存在")

            task = await self.repository.get_by_id(task_id, user_id)
            if task is None:
                raise TaskNotFoundError("任务不存在")

            if task.status not in {"pending", "in_progress"}:
                raise ScheduleConflictError("当前任务状态不允许编辑")

            _validate_constraints(task, changes)

            actual_changes = {
                field: value
                for field, value in changes.items()
                if getattr(task, field) != value
            }
            blocks = await self.time_block_repository.list_by_task_id(
                task_id, user_id
            )

            def response(
                result: Task,
                invalidated: bool = False,
                cancelled_ids: list[UUID] | None = None,
            ) -> TaskConstraintsUpdateResponse:
                return TaskConstraintsUpdateResponse(
                    task=TaskResponse.model_validate(result),
                    schedule_invalidated=invalidated,
                    cancelled_block_ids=cancelled_ids or [],
                )

            if not actual_changes:
                return response(task)

            now = datetime.now(timezone.utc)
            has_started_blocks = any(
                block.status != "cancelled"
                and (
                    block.start_at <= now
                    or block.status == "completed"
                )
                for block in blocks
            )
            hard_fields = {
                "earliest_start_at",
                "deadline_at",
                "estimated_minutes",
                "allow_split",
            }
            hard_changed = bool(hard_fields.intersection(actual_changes))

            if hard_changed and has_started_blocks:
                raise ScheduleConflictError("有历史排程")

            updated_task = await self.repository.update(
                task, actual_changes, user_id
            )

            if not hard_changed:
                return response(updated_task)

            if is_schedule_valid(updated_task, blocks):
                return response(updated_task)

            old_scheduled = [
                block.id for block in blocks
                if block.status == "scheduled"
            ]
            if old_scheduled:
                await self.time_block_repository.patch_status(
                    old_scheduled, "cancelled", user_id
                )

            return response(updated_task, True, old_scheduled)



def _validate_constraints(task: Task, changes: dict) -> None:
    earliest_start_at = changes.get(
        "earliest_start_at", task.earliest_start_at
    )
    preferred_end_at = changes.get(
        "preferred_end_at", task.preferred_end_at
    )
    deadline_at = changes.get("deadline_at", task.deadline_at)

    if (
        earliest_start_at is not None
        and deadline_at is not None
        and earliest_start_at >= deadline_at
    ):
        raise ScheduleConflictError("截止时间必须晚于最早开始时间")

    if (
        earliest_start_at is not None
        and preferred_end_at is not None
        and earliest_start_at >= preferred_end_at
    ):
        raise ScheduleConflictError("期望完成时间必须晚于最早开始时间")

    if (
            preferred_end_at is not None
            and deadline_at is not None
            and preferred_end_at > deadline_at
    ):
        raise ScheduleConflictError("期望完成时间不得晚于截止时间")