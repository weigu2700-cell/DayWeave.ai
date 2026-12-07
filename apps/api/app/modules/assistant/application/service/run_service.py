import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Literal, Sequence
from uuid import UUID, uuid4

from app.agent.context.execution_context import ExecutionContext
from app.agent.gateway.protocol import LLMGateway
from app.agent.protocol import LLMRequest, LLMMessage
from app.agent.runtime.runtime import AgentRuntime
from app.agent.tools.executor import ToolExecutor
from app.agent.tools.registry import ToolRegistry
from app.modules.assistant.schema.schemas import AgentRunRequest, AgentRunResponse
from app.modules.assistant.prompts.system import build_agent_instructions
from app.modules.planning.application.service.create_tasks_and_schedule import CreateTasksAndSchedule
from app.modules.assistant.tools.create_tasks import CreateTasksExecution, build_create_tasks_tool, serialize_result

_MAX_ROUNDS = 3
_MAX_TOOL_CALLS = 2

logger = logging.getLogger(__name__)


def describe_business_outcome(
    execution: CreateTasksExecution,
) -> tuple[Literal["not_attempted", "reported", "unknown"], dict[str, object] | None]:
    """仅根据执行对象推断业务结果，不重新调用 Agent 或工具。"""
    if execution.result is None:
        if execution.request is None:
            return "not_attempted", None
        return "unknown", None

    try:
        business_result = serialize_result(execution.result)
    except Exception:
        logger.exception(
            "业务结果序列化失败，run_id=%s",
            execution.run_id,
        )
        return "unknown", None

    business_state: Literal["not_attempted", "reported", "unknown"] = (
        "unknown"
        if execution.result.status == "unknown"
        else "reported"
    )
    return business_state, business_result


async def run_assistant(
        data: AgentRunRequest,
        user_id: UUID,
        gateway: LLMGateway,
        use_case_factory: Callable[
            [],
            AbstractAsyncContextManager[CreateTasksAndSchedule]
        ],
        *,
        run_id: UUID | None = None,
        execution: CreateTasksExecution | None = None,
        conversation_history: Sequence[LLMMessage] = ()
) -> AgentRunResponse:

    if (
        execution is not None
        and run_id is not None
        and execution.run_id != run_id
    ):
        raise ValueError("execution.run_id 与 run_id 不一致")

    if execution is None:
        execution = CreateTasksExecution(
            run_id=run_id if run_id is not None else uuid4(),
        )

    registry = ToolRegistry()
    registry.register_tool(
        build_create_tasks_tool(
            use_case_factory=use_case_factory,
            execution=execution,
            planning=data.planning,
        )
    )

    runtime = AgentRuntime(
        gateway=gateway,
        executor=ToolExecutor(registry),
    )

    conversation_history_messages = list(conversation_history)

    result = await runtime.run(
        LLMRequest(
            input_text=data.message,
            instructions=build_agent_instructions(data.planning),
            tools=registry.list_definitions(),
            parallel_tool_calls=False,
            conversation_history=conversation_history_messages,
        ),
        context=ExecutionContext(user_id=user_id),
        max_rounds=_MAX_ROUNDS,
        max_tool_calls=_MAX_TOOL_CALLS,
    )

    business_state, business_result = describe_business_outcome(execution)

    return AgentRunResponse(
        run_id=execution.run_id,
        status=result.status,
        stop_reason=result.stop_reason,
        text=result.final_response.text if result.final_response is not None else None,
        business_state=business_state,
        business_result=business_result,
    )
