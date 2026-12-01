from typing import Protocol
from uuid import UUID

from app.domain.models.task import Task
from app.domain.models.task_time_block import TaskTimeBlock


class TaskBlockStore(Protocol):
    def add(self, task_time_block: TaskTimeBlock) -> None: ...

    async def get_with_task(self, block_id: UUID, user_id: UUID) -> tuple[TaskTimeBlock, Task] | None: ...

    async def has_scheduled_block(self, task_id: UUID, user_id: UUID) -> bool: ...

    async def list_by_task_id(self, task_id: UUID, user_id: UUID) -> list[TaskTimeBlock]: ...

    async def patch_status(self, block_ids: list[UUID], status: str, user_id: UUID) -> None: ...
