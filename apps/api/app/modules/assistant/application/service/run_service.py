from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Sequence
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
        conversation_history: Sequence[LLMMessage] = ()
) -> AgentRunResponse:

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

    if execution.result is None:
        business_state = "unknown" if execution.request is not None else "not_attempted"
        business_result = None
    else:
        business_state = (
            "unknown"
            if execution.result.status == "unknown"
            else "reported"
        )
        business_result = serialize_result(execution.result)

    return AgentRunResponse(
        run_id=execution.run_id,
        status=result.status,
        stop_reason=result.stop_reason,
        text=result.final_response.text if result.final_response is not None else None,
        business_state=business_state,
        business_result=business_result,
    )
