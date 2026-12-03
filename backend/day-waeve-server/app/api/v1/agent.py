from functools import partial

from fastapi import APIRouter, HTTPException, status

from app.agent.context.execution_context import ExecutionContext
from app.agent.protocol import LLMRequest
from app.agent.runtime.runtime import AgentRuntime
from app.agent.tools.executor import ToolExecutor
from app.agent.tools.handlers.create_tasks import (
    CreateTasksExecution,
    build_create_tasks_tool,
    serialize_result,
)
from app.agent.tools.registry import ToolRegistry
from app.api.dependencies import CurrentUserId, GatewayDep
from app.composition import open_create_tasks_and_schedule
from app.core.config import settings
from app.db.session import SessionLocal
from app.schemas.agent import AgentRunRequest, AgentRunResponse

router = APIRouter(
    prefix="/agent",
    tags=["agent"],
)

_AGENT_INSTRUCTIONS = """
你是 DayWeave 的个人事务管理助手。
用户提供的排程窗口包含明确的时区与时间，时间一律使用带时区偏移的 ISO 8601 格式。
用户明确要求创建或安排任务时，调用 create_tasks。
tasks 必须是数组。每个任务包含 title 和正整数 estimated_minutes。
例如两个小时写成 {"tasks":[{"title":"学习 Python","estimated_minutes":120}]}。
后端提供排程窗口。「明天」等相对时间已包含在后端窗口中，直接使用示例结构。
可用时间约束字段为 earliest_start_at、deadline_at 和 preferred_end_at。
用户明确指定约束时才填写。
start_at 和 end_at 由排程结果提供，请从工具参数中省略。
工具返回 invalid_arguments 时，按参数结构修正后重试一次。
工具成功或结果未知时，结束写入。只报告工具结果中已确认的创建与排程。
"""

_MAX_ROUNDS = 3
_MAX_TOOL_CALLS = 2


@router.post("/run", response_model=AgentRunResponse)
async def run_agent(
    data: AgentRunRequest,
    user_id: CurrentUserId,
    gateway: GatewayDep,
) -> AgentRunResponse:
    if not settings.agent_write_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent 写入能力仅在本地开发环境开放",
        )

    execution = CreateTasksExecution()

    registry = ToolRegistry()
    registry.register_tool(
        build_create_tasks_tool(
            use_case_factory=partial(
                open_create_tasks_and_schedule,
                SessionLocal,
            ),
            execution=execution,
            planning=data.planning,
        )
    )

    runtime = AgentRuntime(
        gateway=gateway,
        executor=ToolExecutor(registry),
    )

    result = await runtime.run(
        LLMRequest(
            input_text=data.message,
            instructions=_AGENT_INSTRUCTIONS,
            tools=registry.list_definitions(),
            parallel_tool_calls=False,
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
