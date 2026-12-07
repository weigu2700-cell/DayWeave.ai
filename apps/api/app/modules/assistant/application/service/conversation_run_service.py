import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.agent.gateway.protocol import LLMGateway
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.modules.assistant.application.context_builder import (
    build_conversation_history,
    select_complete_turns,
)
from app.modules.assistant.application.service.run_service import (
    describe_business_outcome,
    run_assistant,
)
from app.modules.assistant.schema.schemas import AgentRunRequest, AgentRunResponse
from app.modules.assistant.tools.create_tasks import CreateTasksExecution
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

_MAX_HISTORY_MESSAGES = 40
_MAX_HISTORY_TURNS = 10

logger = logging.getLogger(__name__)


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

    try:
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
    except Exception:
        logger.exception(
            "读取历史消息或构建对话上下文失败，run_id=%s",
            execution.run_id,
        )
        response = AgentRunResponse(
            run_id=execution.run_id,
            status=AgentRunStatus.FAILED,
            stop_reason=AgentStopReason.INTERNAL_ERROR,
            text="暂时无法处理你的请求，请稍后重试。",
            business_state="not_attempted",
            business_result=None,
        )
    else:
        # 本次 Run 专用的业务执行对象，工具 Handler 会就地更新它。
        create_tasks_execution = CreateTasksExecution(
            run_id=execution.run_id,
        )
        try:
            response = await run_assistant(
                data,
                user_id,
                gateway,
                use_case_factory,
                execution=create_tasks_execution,
                conversation_history=conversation_history,
            )
        except Exception:
            logger.exception("Agent 运行失败，run_id=%s", execution.run_id)
            business_state, business_result = describe_business_outcome(
                create_tasks_execution
            )
            response = AgentRunResponse(
                run_id=execution.run_id,
                status=AgentRunStatus.FAILED,
                stop_reason=AgentStopReason.INTERNAL_ERROR,
                text=None,
                business_state=business_state,
                business_result=business_result,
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
