"""Agent API 确定性验收：Mock Gateway + 假用例，不依赖真实数据库与模型。"""

import json
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.agent.gateway.errors import LLMErrorCode, LLMGatewayError
from app.agent.protocol import LLMFunctionCall, LLMResponse
from app.api.dependencies import get_current_user_id, get_llm_gateway
from app.api import dependencies as agent_api
from app.modules.planning.application.create_tasks_models import (
    CreateTaskCommand,
    CreateTasksAndScheduleResult,
    TaskCreationOutcome,
)
from app.core.config import settings
from app.main import app
from app.modules.tasks.application.task_schemas import TaskCreate

USER_ID = UUID("6d2c96c1-4c47-4c65-9ebe-f8ce93b6aa60")
URL = "/api/v1/agent/run"

PAYLOAD = {
    "message": "明天学习两小时",
    "planning": {
        "window": {
            "start_at": "2026-12-04T00:00:00+08:00",
            "end_at": "2026-12-04T23:00:00+08:00",
        },
        "availability": [
            {
                "start_at": "2026-12-04T09:00:00+08:00",
                "end_at": "2026-12-04T18:00:00+08:00",
            }
        ],
    },
}

VALID_ARGS = {"tasks": [{"title": "学习 Python", "estimated_minutes": 120}]}
INVALID_ARGS = {"tasks": [{"title": "学习 Python"}]}


class ScriptedGateway:
    """按round返回预设结果；最后一个结果会被重复使用。"""

    def __init__(self, *steps):
        self._steps = list(steps)
        self.calls = 0
        self.requests = []

    async def generate(self, request):
        self.requests.append(request)
        step = self._steps[min(self.calls, len(self._steps) - 1)]
        self.calls += 1
        if isinstance(step, BaseException):
            raise step
        return step


def text_reply(text: str = "已完成") -> LLMResponse:
    return LLMResponse(
        response_id="reply",
        model="mock",
        status="completed",
        text=text,
    )


def tool_call(arguments: dict, *, name: str = "create_tasks") -> LLMResponse:
    return LLMResponse(
        response_id="call",
        model="mock",
        status="completed",
        text="",
        output_items=[
            LLMFunctionCall(
                call_id=str(uuid4()),
                name=name,
                arguments=json.dumps(arguments, ensure_ascii=False),
            )
        ],
    )


def _outcome(state: str) -> TaskCreationOutcome:
    return TaskCreationOutcome(
        command=CreateTaskCommand(
            data=TaskCreate(title="学习 Python", estimated_minutes=120),
            idempotency_key=uuid4(),
            request_hash="test-hash",
        ),
        task_id=uuid4() if state == "created" else None,
        state=state,
    )


def business_result(
    status: str = "completed",
    *,
    states: tuple[str, ...] = ("created",),
) -> CreateTasksAndScheduleResult:
    return CreateTasksAndScheduleResult(
        status=status,
        creations=tuple(_outcome(state) for state in states),
        scheduling_state="succeeded" if status == "completed" else "not_attempted",
    )


def make_factory(results: list[CreateTasksAndScheduleResult]):
    """替换 create_tasks 工具的用例工厂，并记录每次业务写入。"""

    calls: list = []

    @asynccontextmanager
    async def factory(session_factory):
        async def use_case(request):
            calls.append(request)
            return results[min(len(calls) - 1, len(results) - 1)]

        yield use_case

    return factory, calls


def tool_result_outputs(request) -> list[str]:
    return [
        item.output
        for item in request.history
        if getattr(item, "kind", None) == "tool_result"
    ]


@pytest_asyncio.fixture
async def call_agent(monkeypatch):
    async def invoke(
        gateway: ScriptedGateway,
        factory,
        *,
        authenticated: bool = True,
        write_enabled: bool = True,
    ):
        monkeypatch.setattr(settings, "agent_write_enabled", write_enabled)
        monkeypatch.setattr(agent_api, "open_create_tasks_and_schedule", factory)
        app.dependency_overrides[get_llm_gateway] = lambda: gateway

        if authenticated:
            app.dependency_overrides[get_current_user_id] = lambda: USER_ID
        else:
            app.dependency_overrides.pop(get_current_user_id, None)

        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            headers = (
                {"Authorization": "Bearer " + "A" * 43} if authenticated else {}
            )
            return await client.post(URL, json=PAYLOAD, headers=headers)

    try:
        yield invoke
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_normal_creation_returns_task_id_and_schedule(call_agent):
    gateway = ScriptedGateway(tool_call(VALID_ARGS), text_reply("已创建并排程"))
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["stop_reason"] == "no_tool_calls"
    assert body["business_state"] == "reported"
    assert body["business_result"]["creations"][0]["task_id"]
    assert body["business_result"]["scheduling"]["state"] == "succeeded"
    assert len(writes) == 1
    assert writes[0].user_id == USER_ID


@pytest.mark.asyncio
async def test_unauthenticated_request_returns_401_without_tool(call_agent):
    gateway = ScriptedGateway(text_reply())
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory, authenticated=False)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert gateway.calls == 0
    assert writes == []


@pytest.mark.asyncio
async def test_direct_model_reply_is_not_attempted(call_agent):
    gateway = ScriptedGateway(text_reply("你好，我能帮你管理日程"))
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["text"] == "你好，我能帮你管理日程"
    assert body["business_state"] == "not_attempted"
    assert body["business_result"] is None
    assert writes == []


@pytest.mark.asyncio
async def test_invalid_arguments_can_be_corrected_once(call_agent):
    gateway = ScriptedGateway(
        tool_call(INVALID_ARGS),
        tool_call(VALID_ARGS),
        text_reply("已修正并创建"),
    )
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["business_state"] == "reported"
    assert gateway.calls == 3
    assert any(
        "invalid_arguments" in output
        for output in tool_result_outputs(gateway.requests[1])
    )
    assert len(writes) == 1


@pytest.mark.asyncio
async def test_second_write_after_success_is_rejected(call_agent):
    gateway = ScriptedGateway(
        tool_call(VALID_ARGS),
        tool_call(VALID_ARGS),
        text_reply("已完成"),
    )
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["business_state"] == "reported"
    assert len(writes) == 1
    assert any(
        "write_already_attempted" in output
        for output in tool_result_outputs(gateway.requests[2])
    )


@pytest.mark.asyncio
async def test_gateway_timeout_after_success_preserves_business_result(call_agent):
    gateway = ScriptedGateway(
        tool_call(VALID_ARGS),
        LLMGatewayError(LLMErrorCode.TIMEOUT, "模型调用超时"),
    )
    factory, writes = make_factory([business_result()])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "failed"
    assert body["stop_reason"] == "gateway_error"
    assert body["business_state"] == "reported"
    assert body["business_result"]["creations"][0]["task_id"]
    assert len(writes) == 1


@pytest.mark.asyncio
async def test_unknown_business_result_keeps_confirmed_creation(call_agent):
    gateway = ScriptedGateway(tool_call(VALID_ARGS), text_reply("部分结果待确认"))
    factory, writes = make_factory(
        [business_result(status="unknown", states=("created", "unknown"))]
    )

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["business_state"] == "unknown"
    assert body["business_result"]["status"] == "unknown"
    creations = body["business_result"]["creations"]
    assert creations[0]["task_id"]
    assert creations[1]["task_id"] is None
    assert creations[1]["state"] == "unknown"
    assert len(writes) == 1


@pytest.mark.asyncio
async def test_write_disabled_returns_403_and_skips_tool(call_agent):
    gateway = ScriptedGateway(text_reply())
    factory, writes = make_factory([])

    response = await call_agent(gateway, factory, write_enabled=False)

    assert response.status_code == 403
    assert gateway.calls == 0
    assert writes == []


@pytest.mark.asyncio
async def test_dynamic_instructions_are_passed_to_model(call_agent):
    """Mock Gateway 只验证上下文确实传入请求，不代表模型已理解意图。"""
    gateway = ScriptedGateway(text_reply("已完成"))
    factory, writes = make_factory([])

    response = await call_agent(gateway, factory)

    assert response.status_code == 200, response.text
    assert writes == []
    instructions = gateway.requests[0].instructions
    assert "排程窗口（用户时区）：2026-12-04T00:00:00+08:00 ~ 2026-12-04T23:00:00+08:00" in instructions
    assert "可用时间（用户时区）：2026-12-04T09:00:00+08:00 ~ 2026-12-04T18:00:00+08:00" in instructions
    assert "当前服务端时间（用户时区）" in instructions
    assert "引导用户到工作台" in instructions
