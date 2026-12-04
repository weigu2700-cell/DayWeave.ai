from typing import Protocol
from uuid import UUID

from app.modules.tasks.infrastructure.task import Task
from app.modules.tasks.application.task_schemas import (
    TaskConstraintsUpdateRequest,
    TaskConstraintsUpdateResponse,
    TaskCreate,
    TaskListItem,
    TaskUpdateRequest,
)


class TaskReader(Protocol):
    async def query_task(self, task_id: UUID, user_id: UUID) -> Task: ...


class TaskOperations(TaskReader, Protocol):
    async def create_task(self, data: TaskCreate, user_id: UUID) -> Task: ...

    async def create_task_idempotently(
        self, data: TaskCreate, user_id: UUID, idempotency_key: UUID, *, request_hash: str | None = None,
    ) -> dict[str, object]: ...

    async def list_tasks_with_schedule(self, user_id: UUID) -> list[TaskListItem]: ...

    async def change_task_status(self, task_id: UUID, user_id: UUID, status: str) -> Task: ...

    async def update_task_info(self, task_id: UUID, user_id: UUID, data: TaskUpdateRequest) -> Task: ...

    async def update_task_constraints(
        self, task_id: UUID, user_id: UUID, data: TaskConstraintsUpdateRequest,
    ) -> TaskConstraintsUpdateResponse: ...

    async def edit_task(
        self, task_id: UUID, user_id: UUID, data: TaskUpdateRequest,
    ) -> TaskConstraintsUpdateResponse: ...
