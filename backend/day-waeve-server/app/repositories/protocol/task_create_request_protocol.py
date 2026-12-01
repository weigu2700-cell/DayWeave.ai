from typing import Protocol
from uuid import UUID

from app.domain.models.task_create_request import TaskCreateRequest


class TaskCreateRequestStore(Protocol):
    async def try_claim(self, *, user_id: UUID, idempotency_key: UUID, request_hash: str) -> bool: ...

    async def get_by_key(self, *, user_id: UUID, idempotency_key: UUID) -> TaskCreateRequest | None: ...

    async def save_result(
        self, *, user_id: UUID, idempotency_key: UUID, result: dict[str, object],
    ) -> None: ...
