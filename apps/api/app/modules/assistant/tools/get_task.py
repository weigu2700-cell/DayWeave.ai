from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.agent.context.execution_context import ExecutionContext
from app.agent.tools.errors import ToolResourceNotFoundError
from app.agent.tools.spec import ToolSpec
from app.core.exceptions import TaskNotFoundError
from app.modules.tasks.application.task_schemas import TaskResponse
from app.modules.tasks.application.task_protocol import TaskReader


class GetTaskArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    task_id: UUID


def build_get_task_tool(
    task_reader_factory: Callable[[], AbstractAsyncContextManager[TaskReader]],
) -> ToolSpec:
    async def get_task(*, task_id: UUID, context: ExecutionContext) -> dict[str, object]:
        async with task_reader_factory() as reader:
            try:
                task = await reader.query_task(task_id, context.user_id)
            except TaskNotFoundError as exc:
                raise ToolResourceNotFoundError("任务不存在") from exc

            return TaskResponse.model_validate(task).model_dump(mode="json", exclude={"user_id"})

    return ToolSpec(
        name="get_task",
        description="按任务 ID 查询当前用户的任务详情",
        args_model=GetTaskArgs,
        handler=get_task,
    )
