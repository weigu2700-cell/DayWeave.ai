"""run_assistant 验收测试。

覆盖 6 项验收清单：
1. 不传 run_id：保持旧行为（自动生成 run_id）
2. 显式传入 run_id：响应使用指定 ID
3. 创建任务：使用指定 ID 生成幂等键
4. 传入历史消息：Gateway 收到正确历史
5. 多轮工具调用：会话历史保持不变
6. 不传历史消息：默认空历史，原行为不受影响
"""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4, uuid5

import pytest

from app.agent.gateway.providers.openai_responses import OpenAICompatibleGateway
from app.agent.protocol import LLMFunctionCall, LLMMessage, LLMRequest, LLMResponse
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.modules.assistant.application.service.run_service import run_assistant
from app.modules.assistant.schema.schemas import AgentRunRequest
from app.modules.assistant.tools.create_tasks import CreateTasksExecution
from app.modules.planning.schema.create_tasks_models import (
    CreateTaskCommand,
    CreateTasksAndScheduleRequest,
    CreateTasksAndScheduleResult,
    TaskCreationOutcome,
)
from app.modules.planning.schema.planning_schemas import TimeRange
from app.modules.planning.schema.task_scheduling_schemas import TaskPlanningWindow
from app.modules.tasks.schema.task_schemas import TaskCreate

USER_ID = uuid4()
TASK_ARGS = {"tasks": [{"title": "学习 Python", "estimated_minutes": 120}]}


# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------


def make_request() -> AgentRunRequest:
    start = datetime(2026, 12, 7, tzinfo=timezone.utc)
    return AgentRunRequest(
        message="帮我安排学习任务",
        planning=TaskPlanningWindow(
            window=TimeRange(
                start_at=start,
                end_at=start + timedelta(days=1),
            ),
            availability=(
                TimeRange(
                    start_at=start + timedelta(hours=9),
                    end_at=start + timedelta(hours=12),
                ),
            ),
        ),
    )


def text_reply(text: str = "已完成") -> LLMResponse:
    return LLMResponse(
        response_id="reply",
        model="mock",
        status="completed",
        text=text,
    )


def tool_call(*, call_id: str | None = None) -> LLMResponse:
    return LLMResponse(
        response_id="call",
        model="mock",
        status="completed",
        text="",
        output_items=[
            LLMFunctionCall(
                call_id=call_id or str(uuid4()),
                name="create_tasks",
                arguments=json.dumps(TASK_ARGS, ensure_ascii=False),
            )
        ],
    )


class RecordingGateway:
    """按轮返回预设响应，并记录每轮收到的请求。"""

    def __init__(self, *steps: LLMResponse) -> None:
        self._steps = list(steps)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        index = min(len(self.requests) - 1, len(self._steps) - 1)
        return self._steps[index]


class RecordingUseCaseFactory:
    """记录 create_tasks 工具提交的业务请求，返回固定的假结果。"""

    def __init__(self) -> None:
        self.requests: list[CreateTasksAndScheduleRequest] = []

    @asynccontextmanager
    async def __call__(self):
        command = CreateTaskCommand(
            data=TaskCreate(title="学习 Python", estimated_minutes=120),
            idempotency_key=uuid4(),
            request_hash="test-hash",
        )

        async def use_case(request: CreateTasksAndScheduleRequest):
            self.requests.append(request)
            return CreateTasksAndScheduleResult(
                status="completed",
                creations=(
                    TaskCreationOutcome(
                        command=command,
                        task_id=uuid4(),
                        state="created",
                    ),
                ),
                scheduling_state="succeeded",
            )

        yield use_case


# ---------------------------------------------------------------------------
# 1. 不传 run_id：保持旧行为
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_run_id_generates_run_id_as_before():
    gateway = RecordingGateway(text_reply())

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory()
    )

    assert isinstance(response.run_id, UUID)
    assert response.status == AgentRunStatus.COMPLETED
    assert response.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert response.text == "已完成"
    assert response.business_state == "not_attempted"
    assert len(gateway.requests) == 1


# ---------------------------------------------------------------------------
# 2. 显式传入 run_id：响应使用指定 ID
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_explicit_run_id_is_used_in_response():
    run_id = uuid4()
    gateway = RecordingGateway(text_reply())

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory(),
        run_id=run_id,
    )

    assert response.run_id == run_id


# ---------------------------------------------------------------------------
# 3. 创建任务：使用指定 ID 生成幂等键
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_create_tasks_uses_explicit_run_id_for_idempotency_key():
    run_id = uuid4()
    gateway = RecordingGateway(tool_call(), text_reply())
    factory = RecordingUseCaseFactory()

    response = await run_assistant(
        make_request(), USER_ID, gateway, factory,
        run_id=run_id,
    )

    assert len(factory.requests) == 1
    commands = factory.requests[0].commands
    assert len(commands) == 1
    assert commands[0].idempotency_key == uuid5(run_id, "create_tasks:0")
    assert response.business_state == "reported"


# ---------------------------------------------------------------------------
# 4. 传入历史消息：Gateway 收到正确历史
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_conversation_history_reaches_gateway():
    history = [
        LLMMessage(role="user", content="历史提问"),
        LLMMessage(role="assistant", content="历史回答"),
    ]
    gateway = RecordingGateway(text_reply())

    await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory(),
        conversation_history=history,
    )

    assert gateway.requests[0].conversation_history == history
    payload = OpenAICompatibleGateway._build_input(gateway.requests[0])
    assert payload[:3] == [
        {"role": "user", "content": "历史提问"},
        {"role": "assistant", "content": "历史回答"},
        {"role": "user", "content": "帮我安排学习任务"},
    ]


# ---------------------------------------------------------------------------
# 5. 多轮工具调用：会话历史保持不变
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_multi_round_tool_calls_leave_conversation_history_unchanged():
    history = (
        LLMMessage(role="user", content="历史提问"),
        LLMMessage(role="assistant", content="历史回答"),
    )
    snapshot = list(history)
    gateway = RecordingGateway(
        tool_call(call_id="call-1"),
        tool_call(call_id="call-2"),
        text_reply(),
    )

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory(),
        conversation_history=history,
    )

    assert response.status == AgentRunStatus.COMPLETED
    assert len(gateway.requests) == 3
    assert all(
        request.conversation_history == snapshot
        for request in gateway.requests
    )
    assert list(history) == snapshot


# ---------------------------------------------------------------------------
# 6. 不传历史消息：默认空历史，原行为不受影响
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_conversation_history_keeps_default_behavior():
    gateway = RecordingGateway(text_reply())

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory()
    )

    assert gateway.requests[0].conversation_history == []
    assert response.text == "已完成"
    assert response.business_state == "not_attempted"


# ---------------------------------------------------------------------------
# D.5.2：外部传入 execution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_external_execution_is_updated_by_tool_handler():
    run_id = uuid4()
    execution = CreateTasksExecution(run_id=run_id)
    gateway = RecordingGateway(tool_call(), text_reply())
    factory = RecordingUseCaseFactory()

    response = await run_assistant(
        make_request(), USER_ID, gateway, factory,
        execution=execution,
    )

    # 工具 Handler 就地更新调用方提供的对象，没有重新创建执行对象
    assert response.run_id == run_id
    assert execution.request is factory.requests[0]
    assert execution.result is not None
    assert execution.request.commands[0].idempotency_key == uuid5(
        run_id, "create_tasks:0"
    )
    assert response.business_state == "reported"


@pytest.mark.asyncio
async def test_matching_run_id_and_execution_are_accepted():
    run_id = uuid4()
    execution = CreateTasksExecution(run_id=run_id)
    gateway = RecordingGateway(tool_call(), text_reply())

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory(),
        run_id=run_id,
        execution=execution,
    )

    assert response.run_id == run_id
    assert execution.request is not None
    assert execution.result is not None


@pytest.mark.asyncio
async def test_conflicting_run_id_and_execution_raise_value_error():
    execution = CreateTasksExecution(run_id=uuid4())
    gateway = RecordingGateway(text_reply())

    with pytest.raises(ValueError, match="不一致"):
        await run_assistant(
            make_request(), USER_ID, gateway, RecordingUseCaseFactory(),
            run_id=uuid4(),
            execution=execution,
        )

    assert gateway.requests == []
    assert execution.request is None
    assert execution.result is None


@pytest.mark.asyncio
async def test_serialization_failure_reports_unknown_not_attempted(monkeypatch):
    from app.modules.assistant.application.service import run_service

    def broken_serialize(result):
        raise RuntimeError("serialize broken")

    monkeypatch.setattr(run_service, "serialize_result", broken_serialize)
    gateway = RecordingGateway(tool_call(), text_reply())

    response = await run_assistant(
        make_request(), USER_ID, gateway, RecordingUseCaseFactory()
    )

    assert response.business_state == "unknown"
    assert response.business_result is None
