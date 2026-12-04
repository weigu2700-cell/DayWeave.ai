from uuid import UUID

from app.core.exceptions import TaskCreateIdempotencyConflictError
from app.core.idempotency import build_request_hash
from app.infrastructure.database.models import Task
from app.modules.tasks.infrastructure.task_create_request_repository import TaskCreateRequestRepository
from app.modules.tasks.application.task_schemas import TaskCreate, TaskResponse
from app.modules.tasks.application.task_create_request_protocol import TaskCreationRequests


class TaskCreateRequestService(TaskCreationRequests):
    def __init__(self, repository: TaskCreateRequestRepository) -> None:
        self.repository = repository

    async def claim_or_replay(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        data: TaskCreate,
        request_hash: str | None = None,
    ) -> dict[str, object] | None:
        request_hash = request_hash if request_hash is not None else build_request_hash(data)
        if await self.repository.try_claim(
            user_id=user_id, idempotency_key=idempotency_key, request_hash=request_hash,
        ):
            return None

        record = await self.repository.get_by_key(user_id=user_id, idempotency_key=idempotency_key)
        if record is None:
            raise RuntimeError("找不到已认领的任务创建记录")
        if record.request_hash != request_hash:
            raise TaskCreateIdempotencyConflictError("该 Idempotency-Key 已用于不同的任务创建请求")
        if record.result is None:
            raise RuntimeError("已认领的任务创建记录缺少结果")
        return record.result


    async def save_task_result(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        task: Task,
    ) -> dict[str, object]:
        result = TaskResponse.model_validate(task).model_dump(mode="json")
        await self.repository.save_result(
            user_id=user_id,
            idempotency_key=idempotency_key,
            result=result,
        )
        return result
