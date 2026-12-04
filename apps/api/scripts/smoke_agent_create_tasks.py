import asyncio
import json
from datetime import datetime, time, timedelta
from functools import partial
from uuid import UUID
from zoneinfo import ZoneInfo

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app.agent.context.execution_context import ExecutionContext
from app.agent.gateway.errors import LLMGatewayError
from app.agent.gateway.providers.openai_responses import OpenAICompatibleGateway
from app.agent.protocol import LLMFunctionCall, LLMRequest, LLMResponse, LLMToolResult
from app.agent.runtime.runtime import AgentRuntime
from app.agent.tools.errors import ToolArgumentsError
from app.agent.tools.executor import ToolExecutor
from app.modules.assistant.tools.create_tasks import (
    CreateTasksExecution,
    build_create_tasks_tool,
    serialize_result,
)
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.spec import ToolSpec
from app.bootstrap.composition import open_create_tasks_and_schedule
from app.core.config import settings
from app.infrastructure.database.session import SessionLocal
from app.modules.planning.application.planning_schemas import TimeRange
from app.modules.planning.application.task_scheduling_schemas import TaskPlanningWindow


class SmokeGateway(OpenAICompatibleGateway):
    async def generate(self, request: LLMRequest) -> LLMResponse:
        try:
            response = await super().generate(request)
        except LLMGatewayError as exc:
            print(f"模型网关错误 {exc.code.value}，HTTP 状态 {exc.status_code}")
            raise
        if response.status != "completed":
            print(f"模型响应状态 {response.status}")
        return response


class SmokeToolExecutor(ToolExecutor):
    def prepare(self, call: LLMFunctionCall) -> tuple[ToolSpec, BaseModel]:
        try:
            return super().prepare(call)
        except ToolArgumentsError as exc:
            if isinstance(exc.__cause__, ValidationError):
                for error in exc.__cause__.errors(include_input=False, include_context=False, include_url=False):
                    path = ".".join(str(part) for part in error["loc"]) or "请求体"
                    print(f"工具参数校验失败，字段 {path}，类型 {error['type']}")
            raise

    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        result = await super().execute(call, context)
        payload = json.loads(result.output)
        if not payload["ok"]:
            print(f"工具 {call.name} 执行失败，错误码 {payload['error']['code']}")
        return result


def build_planning() -> TaskPlanningWindow:
    tz = ZoneInfo("Asia/Shanghai")

    tomorrow = datetime.now(tz).date() + timedelta(days=1)

    def at(hour: int, minute: int = 0) -> datetime:
        return datetime.combine(tomorrow, time(hour, minute), tzinfo=tz)

    available_time = TimeRange(
        start_at=at(0),
        end_at=at(23, 59),
    )
    _am = TimeRange(
        start_at=at(9),
        end_at=at(12),
    )
    _pm = TimeRange(
        start_at=at(14),
        end_at=at(18),
    )
    return TaskPlanningWindow(
        window=available_time,
        availability=(_am, _pm),
    )

async def main(user_id: UUID) -> int:
    if settings.llm_api_key is None or settings.llm_base_url is None:
        raise RuntimeError("请先配置 DASHSCOPE_API_KEY 和 DASHSCOPE_BASE_URL")

    async with AsyncOpenAI(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout,
            max_retries=0,
    ) as ai:

        gateway = SmokeGateway(
            ai_client=ai,
            model=settings.llm_model
        )

        execution = CreateTasksExecution()
        planning = build_planning()

        registry = ToolRegistry()


        registry.register_tool(
            build_create_tasks_tool(
                use_case_factory=partial(
                    open_create_tasks_and_schedule,
                    SessionLocal,
                ),
                execution=execution,
                planning=planning,
            )
        )

        executor = SmokeToolExecutor(registry)

        runtime = AgentRuntime(
            gateway=gateway,
            executor=executor,
        )

        request = LLMRequest(
            input_text="明天帮我安排两个小时学习 Python",
            instructions="""
            你是 DayWeave 的个人事务管理助手。
            当前时区为 Asia/Shanghai。
            用户明确要求创建任务时，调用 create_tasks。
            tasks 必须是数组。每个任务包含 title 和正整数 estimated_minutes。
            例如两个小时写成 {"tasks":[{"title":"学习 Python","estimated_minutes":120}]}。
            后端提供排程窗口。「明天」已包含在后端窗口中，直接使用示例结构。
            可用时间约束字段为 earliest_start_at、deadline_at 和 preferred_end_at。
            用户明确指定约束时才填写，值使用带时区偏移的 ISO 8601 时间。
            start_at 和 end_at 由排程结果提供，请从工具参数中省略。
            工具返回 invalid_arguments 时，按参数结构修正后重试一次。
            工具成功或结果未知时，结束写入。只报告工具结果中已确认的创建与排程。
            """,
            tools=registry.list_definitions(),
            parallel_tool_calls=False,
        )

        result = await runtime.run(
            request,
            context=ExecutionContext(user_id=user_id),
            max_rounds=3,
            max_tool_calls=2,
        )

        print(f"运行状态 {result.status.value}，结束原因 {result.stop_reason.value}")
        print(f"模型轮次 {result.stats.round_count}，已返回结果的工具调用 {result.stats.tool_call_count}")
        if result.rejected_response is not None:
            names = ", ".join(call.name for call in result.rejected_response.function_calls)
            print(f"预校验拒绝的工具 {names or '无'}")
        if execution.result is None:
            stage = "创建用例已开始，结果待确认" if execution.request is not None else "创建用例未开始"
            print(stage)
            return 1

        print("任务创建和排程结果", json.dumps(serialize_result(execution.result), ensure_ascii=False))
        return 0 if result.status.value == "completed" and execution.result.status == "completed" else 1

user_id = UUID("6d2c96c1-4c47-4c65-9ebe-f8ce93b6aa60")

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(user_id=user_id)))
