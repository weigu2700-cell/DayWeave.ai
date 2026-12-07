from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.agent.gateway.protocol import LLMGateway
from app.modules.assistant.application.context_builder import (
    build_conversation_history,
    select_complete_turns,
)
from app.modules.assistant.application.service.run_service import run_assistant
from app.modules.assistant.schema.schemas import AgentRunRequest, AgentRunResponse
from app.modules.conversations.application.conversation_protocol import (
    ConversationProtocol,
)
from app.modules.conversations.application.models import (
    BeginRunResult,
    FinishRunRequest,
)
from app.modules.planning.application.service.create_tasks_and_schedule import (
    CreateTasksAndSchedule,
)

# 一次载入足够多的近期消息，再从中挑选完整的对话轮次。
_MAX_HISTORY_MESSAGES = 40
_MAX_HISTORY_TURNS = 10


async def run_conversation_assistant(
    *,
    conversation_id: UUID,
    data: AgentRunRequest,
    user_id: UUID,
    gateway: LLMGateway,
    conversation_service_factory: Callable[
        [], AbstractAsyncContextManager[ConversationProtocol]
    ],
    use_case_factory: Callable[
        [], AbstractAsyncContextManager[CreateTasksAndSchedule]
    ],
) -> AgentRunResponse:

    async with conversation_service_factory() as conversation_service:
        execution: BeginRunResult = await conversation_service.begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content=data.message,
        )

    async with conversation_service_factory() as conversation_service:
        messages = await conversation_service.load_run_history(
            execution=execution,
            limit=_MAX_HISTORY_MESSAGES,
        )

    selected_turns = select_complete_turns(
        messages,
        max_turns=_MAX_HISTORY_TURNS,
    )

    conversation_history = build_conversation_history(selected_turns)

    response = await run_assistant(
        data,
        user_id,
        gateway,
        use_case_factory,
        run_id=execution.run_id,
        conversation_history=conversation_history,
    )

    finish_request = FinishRunRequest(
        content=response.text,
        run_status=response.status.value,
        stop_reason=response.stop_reason.value,
        business_state=response.business_state,
        business_result=response.business_result,
    )

    async with conversation_service_factory() as conversation_service:
        await conversation_service.finish_run(
            execution=execution,
            request=finish_request,
        )

    return response
