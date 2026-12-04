from dataclasses import dataclass, field
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.modules.tasks.application.task_schemas import TaskCreate
from app.modules.planning.application.create_tasks_models import (
    CreateTasksAndScheduleRequest,
    CreateTasksAndScheduleResult,
)
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import uuid5

from app.agent.context.execution_context import ExecutionContext
from app.agent.tools.errors import ToolWriteAlreadyAttemptedError
from app.agent.tools.spec import ToolSpec

from app.modules.planning.application.create_tasks_and_schedule import (
    CreateTasksAndSchedule,
)
from app.modules.planning.application.create_tasks_models import CreateTaskCommand
from app.core.idempotency import build_request_hash
from app.modules.planning.application.task_scheduling_schemas import (
    CreateTaskAndScheduleRequest,
    TaskPlanningWindow,
)
from app.modules.planning.domain.engine.models import TimeRange
from app.modules.planning.application.scheduling_protocol import (
    AutoSchedulingRequest,
)


class AgentTaskCreate(TaskCreate):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
    )

    allow_split: bool = Field(
        default=True,
        description="是否允许拆分任务",
    )


class CreateTasksArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tasks: list[AgentTaskCreate] = Field(
        min_length=1,
        max_length=5,
        description="需要创建并自动排程的任务列表",
    )


@dataclass(slots=True)
class CreateTasksExecution:
    run_id: UUID = field(default_factory=uuid4)

    request: CreateTasksAndScheduleRequest | None = None

    result: CreateTasksAndScheduleResult | None = None


def serialize_result(
    result: CreateTasksAndScheduleResult,
) -> dict[str, object]:

    scheduling = result.scheduling

    return {
        "status": result.status,
        "creations": [
            {
                "title": item.command.data.title,
                "task_id": (
                    str(item.task_id)
                    if item.task_id is not None
                    else None
                ),
                "state": item.state,
                "reason": item.reason,
            }
            for item in result.creations
        ],
        "scheduling": {
            "state": result.scheduling_state,
            "reason": result.scheduling_reason,
            "summaries": [
                {
                    "task_id": str(item.task_id),
                    "coverage": item.coverage,
                    "reserved_minutes": item.reserved_minutes,
                    "allocated_minutes": item.allocated_minutes,
                    "unallocated_minutes": item.unallocated_minutes,
                    "reason": item.reason,
                }
                for item in scheduling.plan.summaries
            ] if scheduling is not None else [],
            "blocks": [
                {
                    "task_id": str(block.task_id),
                    "start_at": block.start_at.isoformat(),
                    "end_at": block.end_at.isoformat(),
                }
                for block in scheduling.plan.blocks
            ] if scheduling is not None else [],
            "persisted_block_ids": [
                str(block_id)
                for block_id in scheduling.persisted_block_ids
            ] if scheduling is not None else [],
        },
    }

def build_create_tasks_tool(
    use_case_factory: Callable[
        [], AbstractAsyncContextManager[CreateTasksAndSchedule]
    ],
    execution: CreateTasksExecution,
    planning: TaskPlanningWindow,
) -> ToolSpec:

    async def create_tasks(
        *,
        tasks: list[dict[str, object]],
        context: ExecutionContext,
    ) -> dict[str, object]:

        if execution.request is not None:
            raise ToolWriteAlreadyAttemptedError()

        commands: list[CreateTaskCommand] = []

        for index, item in enumerate(tasks):

            task = TaskCreate.model_validate(item)

            idempotency_key = uuid5(
                execution.run_id,
                f"create_tasks:{index}",
            )

            request_hash = build_request_hash(
                CreateTaskAndScheduleRequest(
                    task=task,
                    planning=planning,
                )
            )

            commands.append(
                CreateTaskCommand(
                    data=task,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                )
            )

        planning_request = AutoSchedulingRequest(
            window=TimeRange(
                planning.window.start_at,
                planning.window.end_at,
            ),
            availability=tuple(
                TimeRange(slot.start_at, slot.end_at)
                for slot in planning.availability
            ),
        )

        request = CreateTasksAndScheduleRequest(
            user_id=context.user_id,
            commands=tuple(commands),
            planning_request=planning_request,
        )

        execution.request = request

        async with use_case_factory() as use_case:

            result = await use_case(request)

            execution.result = result

        return serialize_result(result)

    return ToolSpec(
        name="create_tasks",
        description=(
            "为当前用户创建一个或多个任务，"
            "并在后端指定的排程窗口内自动安排时间。"
            "只有用户明确要求创建或安排任务时才调用。"
            "任务信息不足时应先询问用户。"
        ),
        args_model=CreateTasksArgs,
        handler=create_tasks,
    )