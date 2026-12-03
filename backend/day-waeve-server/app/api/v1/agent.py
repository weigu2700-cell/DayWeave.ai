from datetime import datetime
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
from app.schemas.task_scheduling import TaskPlanningWindow

router = APIRouter(
    prefix="/agent",
    tags=["agent"],
)

def build_agent_instructions(
    planning: TaskPlanningWindow,
    *,
    now: datetime | None = None,
) -> str:
    """按服务端排程上下文构造 Agent 指令。

    窗口与可用时间由服务端换算并带时区偏移，是用户本地时区的权威来源；
    已明确的上下文不要求模型反问时区，但用户显式指定的日期/时区不得被静默忽略。
    """
    tz = planning.window.start_at.tzinfo
    current = (now or datetime.now(tz)).astimezone(tz)
    availability = "、".join(
        f"{slot.start_at.isoformat()} ~ {slot.end_at.isoformat()}"
        for slot in planning.availability
    ) or "未提供可用时间偏好，使用整个排程窗口"

    return f"""
你是 DayWeave 的个人事务管理助手。

当前服务端时间（用户时区）：{current.isoformat()}
排程窗口（用户时区）：{planning.window.start_at.isoformat()} ~ {planning.window.end_at.isoformat()}
可用时间（用户时区）：{availability}

排程窗口与可用时间已由服务端换算并带有明确的时区偏移，这就是当前用户的本地时区。「明天」等相对时间已包含在窗口中，直接按上面的绝对时间安排，不要反问用户使用哪个时区，也不要让用户重复提供日期。
只有当用户显式给出与上述窗口不同的日期或时区时，才在回复中明确指出差异并请用户确认；在用户确认前不要调用 create_tasks 创建与用户指定不符的安排。不要静默忽略用户的指定，也不要自行修改工具参数里的窗口或可用时间。
用户明确要求创建或安排任务时，调用 create_tasks。
tasks 必须是数组。每个任务包含 title 和正整数 estimated_minutes。
例如两个小时写成 {{"tasks":[{{"title":"学习 Python","estimated_minutes":120}}]}}。
可用时间约束字段为 earliest_start_at、deadline_at 和 preferred_end_at，用户明确指定约束时才填写。
start_at 和 end_at 由排程结果提供，请从工具参数中省略。
工具返回 invalid_arguments 时，按参数结构修正后重试一次。
工具成功或结果未知时，结束写入。只报告工具结果中已确认的创建与排程。

当前只支持创建任务并在上述窗口内自动排程，不支持修改、改期或取消已有任务。用户要求修改或改期已有任务时，明确说明当前能力边界，引导用户到工作台的任务列表或日历中修改；不要把「重新创建」当作修改的替代方案默认建议给用户。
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
            instructions=build_agent_instructions(data.planning),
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
