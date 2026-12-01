from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import TaskCreateRequest

from app.repositories.protocol.task_create_request_protocol import TaskCreateRequestStore


class TaskCreateRequestRepository(TaskCreateRequestStore):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def try_claim(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        request_hash: str,
    ) -> bool:
        stmt = (
            insert(TaskCreateRequest)
            .values(user_id=user_id, idempotency_key=idempotency_key, request_hash=request_hash)
            .on_conflict_do_nothing(
                index_elements=[TaskCreateRequest.user_id, TaskCreateRequest.idempotency_key],
            )
            .returning(TaskCreateRequest.id)
        )
        return (await self.session.scalar(stmt)) is not None

    async def get_by_key(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
    ) -> TaskCreateRequest | None:
        stmt = select(TaskCreateRequest).where(
            TaskCreateRequest.user_id == user_id,
            TaskCreateRequest.idempotency_key == idempotency_key,
        )
        return await self.session.scalar(stmt)

    async def save_result(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        result: dict[str, object],
    ) -> None:
        stmt = (
            update(TaskCreateRequest)
            .where(
                TaskCreateRequest.user_id == user_id,
                TaskCreateRequest.idempotency_key == idempotency_key,
                TaskCreateRequest.result.is_(None),
            )
            .values(result=result)
            .returning(TaskCreateRequest.id)
        )
        if await self.session.scalar(stmt) is None:
            raise RuntimeError("找不到待保存结果的任务创建记录")
