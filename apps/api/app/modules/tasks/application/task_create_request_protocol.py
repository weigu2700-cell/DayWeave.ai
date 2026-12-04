from typing import Protocol
from uuid import UUID

from app.modules.tasks.infrastructure.task import Task
from app.modules.tasks.application.task_schemas import TaskCreate


class TaskCreationRequests(Protocol):
    async def claim_or_replay(
        self, *, user_id: UUID, idempotency_key: UUID, data: TaskCreate, request_hash: str | None = None,
    ) -> dict[str, object] | None: ...

    async def save_task_result(
        self, *, user_id: UUID, idempotency_key: UUID, task: Task,
    ) -> dict[str, object]: ...
