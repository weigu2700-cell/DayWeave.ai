import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Literal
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
_CANCELLATION_CLEANUP_TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)

_HISTORY_FAILURE_TEXT = "暂时无法处理你的请求，请稍后重试。"


def _failed_response(
    run_id: UUID,
    *,
    business_state: Literal["not_attempted", "reported", "unknown"],
    business_result: dict[str, object] | None = None,
    text: str | None = None,
) -> AgentRunResponse:
    return AgentRunResponse(
        run_id=run_id,
        status=AgentRunStatus.FAILED,
        stop_reason=AgentStopReason.INTERNAL_ERROR,
        text=text,
        business_state=business_state,
        business_result=business_result,
    )


def _cancelled_response(
    run_id: UUID,
    *,
    business_state: Literal["not_attempted", "reported", "unknown"],
    business_result: dict[str, object] | None = None,
) -> AgentRunResponse:
    return AgentRunResponse(
        run_id=run_id,
        status=AgentRunStatus.STOPPED,
        stop_reason=AgentStopReason.RUN_CANCELLED,
        business_state=business_state,
        business_result=business_result,
    )


def _build_finish_request(response: AgentRunResponse) -> FinishRunRequest:
    return FinishRunRequest(
        content=response.text,
        run_status=response.status.value,
        stop_reason=response.stop_reason.value,
        business_state=response.business_state,
        business_result=response.business_result,
    )


async def _finish_cancelled_run(
    conversation_service_factory: Callable[
        [], AbstractAsyncContextManager[ConversationProtocol]
    ],
    execution: BeginRunResult,
    response: AgentRunResponse,
) -> None:
    """取消后尽力落库，不重新执行 Agent；收尾失败不能吞掉 CancelledError。"""
    try:
        async with asyncio.timeout(_CANCELLATION_CLEANUP_TIMEOUT_SECONDS):
            async with conversation_service_factory() as conversation_service:
                await conversation_service.finish_run(
                    execution=execution,
                    request=_build_finish_request(response),
                )
    except (Exception, asyncio.CancelledError):
        logger.exception("取消收尾失败，run_id=%s", execution.run_id)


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
    except asyncio.CancelledError:
        logger.warning(
            "读取历史消息或构建上下文时被取消，run_id=%s",
            execution.run_id,
        )
        response = _cancelled_response(
            execution.run_id,
            business_state="not_attempted",
        )
        await _finish_cancelled_run(
            conversation_service_factory, execution, response
        )
        raise
    except Exception:
        logger.exception(
            "读取历史消息或构建对话上下文失败，run_id=%s",
            execution.run_id,
        )
        response = _failed_response(
            execution.run_id,
            business_state="not_attempted",
            text=_HISTORY_FAILURE_TEXT,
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
        except asyncio.CancelledError:
            logger.warning("Agent 运行被取消，run_id=%s", execution.run_id)
            business_state, business_result = describe_business_outcome(
                create_tasks_execution
            )
            response = _cancelled_response(
                execution.run_id,
                business_state=business_state,
                business_result=business_result,
            )
            await _finish_cancelled_run(
                conversation_service_factory, execution, response
            )
            raise
        except Exception:
            logger.exception("Agent 运行失败，run_id=%s", execution.run_id)
            business_state, business_result = describe_business_outcome(
                create_tasks_execution
            )
            response = _failed_response(
                execution.run_id,
                business_state=business_state,
                business_result=business_result,
            )

    finish_request = _build_finish_request(response)

    try:
        async with conversation_service_factory() as conversation_service:
            await conversation_service.finish_run(
                execution=execution,
                request=finish_request,
            )
    except Exception:
        logger.exception("运行收尾失败，run_id=%s", execution.run_id)
        raise

    return response
