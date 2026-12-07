"""run_conversation_assistant 编排验收测试。

覆盖 8 项编排步骤：
1. begin_run 在独立 Session 中执行，参数正确
2. load_run_history 在新的 Session 中执行，传入 execution 与 limit
3. 仅最近的完整对话轮次进入历史
4. 历史被构建为 LLMMessage 并注入 run_assistant / Gateway
5. run_assistant 收到 execution.run_id
6. AgentRunResponse 正确转换为 FinishRunRequest
7. finish_run 在新的 Session 中执行
8. 返回 run_assistant 的 AgentRunResponse
"""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4, uuid5

import pytest

from app.agent.protocol import LLMFunctionCall, LLMMessage, LLMRequest, LLMResponse
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.modules.assistant.application.service.conversation_run_service import (
    _MAX_HISTORY_MESSAGES,
    _MAX_HISTORY_TURNS,
    run_conversation_assistant,
)
from app.modules.assistant.schema.schemas import AgentRunRequest
from app.modules.conversations.application.models import (
    BeginRunResult,
    FinishRunRequest,
)
from app.modules.conversations.model.message import Message
from app.modules.planning.schema.create_tasks_models import (
    CreateTaskCommand,
    CreateTasksAndScheduleRequest,
    CreateTasksAndScheduleResult,
    TaskCreationOutcome,
)
from app.modules.planning.schema.planning_schemas import TimeRange
from app.modules.planning.schema.task_scheduling_schemas import TaskPlanningWindow
from app.modules.tasks.schema.task_schemas import TaskCreate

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


def make_turn(
    sequence: int,
    *,
    run_id=None,
    user_content: str | None = "提问",
    assistant_content: str | None = "回答",
    assistant_status: str | None = "completed",
) -> tuple[Message, Message]:
    run_id = run_id if run_id is not None else uuid4()
    return (
        Message(
            role="user",
            content=user_content,
            run_id=run_id,
            sequence=sequence,
        ),
        Message(
            role="assistant",
            content=assistant_content,
            run_status=assistant_status,
            run_id=run_id,
            sequence=sequence + 1,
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
    def __init__(self, *steps: LLMResponse) -> None:
        self._steps = list(steps)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        index = min(len(self.requests) - 1, len(self._steps) - 1)
        return self._steps[index]


class FailingGateway:
    async def generate(self, request: LLMRequest) -> LLMResponse:
        raise RuntimeError("gateway down")


class RecordingUseCaseFactory:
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


class FakeConversationService:
    def __init__(
        self,
        *,
        execution: BeginRunResult,
        history: list[Message],
    ) -> None:
        self.execution = execution
        self.history = history
        self.begin_calls: list[tuple] = []
        self.load_calls: list[tuple] = []
        self.finish_calls: list[tuple] = []

    async def begin_run(self, *, conversation_id, user_id, content):
        self.begin_calls.append((conversation_id, user_id, content))
        return self.execution

    async def load_run_history(self, *, execution, limit):
        self.load_calls.append((execution, limit))
        return self.history

    async def finish_run(self, *, execution, request):
        self.finish_calls.append((execution, request))


class ConversationServiceFactory:
    """每次调用返回独立 Session / Service，并记录全部实例。"""

    def __init__(
        self,
        *,
        execution: BeginRunResult,
        history: list[Message] | None = None,
    ) -> None:
        self.execution = execution
        self.history = history or []
        self.services: list[FakeConversationService] = []

    @asynccontextmanager
    async def __call__(self):
        service = FakeConversationService(
            execution=self.execution,
            history=self.history,
        )
        self.services.append(service)
        yield service


def make_execution() -> BeginRunResult:
    return BeginRunResult(
        conversation_id=uuid4(),
        user_id=uuid4(),
        run_id=uuid4(),
        user_message_id=uuid4(),
        assistant_message_id=uuid4(),
        user_message_sequence=9,
    )


async def run_orchestration(
    *,
    factory: ConversationServiceFactory,
    gateway,
    data: AgentRunRequest | None = None,
    use_case_factory: RecordingUseCaseFactory | None = None,
):
    execution = factory.execution
    return await run_conversation_assistant(
        conversation_id=execution.conversation_id,
        data=data if data is not None else make_request(),
        user_id=execution.user_id,
        gateway=gateway,
        conversation_service_factory=factory,
        use_case_factory=use_case_factory or RecordingUseCaseFactory(),
    )


# ---------------------------------------------------------------------------
# 1-2, 5-8：完整编排与外部交互
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_orchestration_runs_all_eight_steps():
    execution = make_execution()
    conversation_id = execution.conversation_id
    user_id = execution.user_id
    data = make_request()
    history = list(make_turn(1, user_content="历史提问", assistant_content="历史回答"))
    factory = ConversationServiceFactory(execution=execution, history=history)
    gateway = RecordingGateway(text_reply("本轮回答"))

    response = await run_orchestration(
        factory=factory,
        gateway=gateway,
        data=data,
    )

    # 1. begin_run 在第一个 Session 中执行，参数正确
    assert len(factory.services) == 3
    assert len({id(service) for service in factory.services}) == 3
    begin_service, load_service, finish_service = factory.services
    assert begin_service.begin_calls == [
        (conversation_id, user_id, data.message)
    ]
    assert begin_service.load_calls == []
    assert begin_service.finish_calls == []

    # 2. load_run_history 在新的 Session 中执行
    assert load_service.begin_calls == []
    assert load_service.load_calls == [(execution, _MAX_HISTORY_MESSAGES)]
    assert load_service.finish_calls == []

    # 4-5. 历史进入 Gateway，且使用 execution.run_id
    assert gateway.requests[0].conversation_history == [
        LLMMessage(role="user", content="历史提问"),
        LLMMessage(role="assistant", content="历史回答"),
    ]
    assert response.run_id == execution.run_id

    # 6. AgentRunResponse 转换为 FinishRunRequest
    expected_finish_request = FinishRunRequest(
        content=response.text,
        run_status=response.status.value,
        stop_reason=response.stop_reason.value,
        business_state=response.business_state,
        business_result=response.business_result,
    )

    # 7. finish_run 在第三个 Session 中执行
    assert finish_service.begin_calls == []
    assert finish_service.load_calls == []
    assert finish_service.finish_calls == [
        (execution, expected_finish_request)
    ]

    # 8. 返回 run_assistant 的结果
    assert response.status == AgentRunStatus.COMPLETED
    assert response.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert response.text == "本轮回答"
    assert response.business_state == "not_attempted"


# ---------------------------------------------------------------------------
# 3-4：仅最近完整对话轮次进入历史
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_only_recent_complete_turns_are_injected():
    all_turns = [
        make_turn(
            index * 2 + 1,
            user_content=f"Q{index}",
            assistant_content=f"A{index}",
        )
        for index in range(1, _MAX_HISTORY_TURNS + 2)
    ]
    expected_turns = all_turns[-_MAX_HISTORY_TURNS:]
    orphan = Message(
        role="assistant",
        content="孤立回答",
        run_status="completed",
        run_id=uuid4(),
        sequence=(_MAX_HISTORY_TURNS + 1) * 2 + 1,
    )
    history = [message for turn in all_turns for message in turn] + [orphan]
    factory = ConversationServiceFactory(
        execution=make_execution(),
        history=history,
    )
    gateway = RecordingGateway(text_reply())

    await run_orchestration(factory=factory, gateway=gateway)

    assert gateway.requests[0].conversation_history == [
        LLMMessage(role=message.role, content=message.content)
        for turn in expected_turns
        for message in turn
    ]


@pytest.mark.asyncio
async def test_no_complete_turns_gives_empty_history():
    factory = ConversationServiceFactory(
        execution=make_execution(),
        history=[
            Message(
                role="assistant",
                content="尚未生成",
                run_status="pending",
                sequence=1,
            )
        ],
    )
    gateway = RecordingGateway(text_reply())

    await run_orchestration(factory=factory, gateway=gateway)

    assert gateway.requests[0].conversation_history == []


# ---------------------------------------------------------------------------
# 6：业务结果也写入 FinishRunRequest
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_finish_request_carries_business_result():
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(tool_call(), text_reply("已安排"))
    use_case_factory = RecordingUseCaseFactory()

    response = await run_orchestration(
        factory=factory,
        gateway=gateway,
        use_case_factory=use_case_factory,
    )

    assert response.business_state == "reported"
    assert response.business_result is not None
    finish_request = factory.services[2].finish_calls[0][1]
    assert finish_request.content == "已安排"
    assert finish_request.run_status == "completed"
    assert finish_request.stop_reason == "no_tool_calls"
    assert finish_request.business_state == "reported"
    assert finish_request.business_result == response.business_result
    assert len(use_case_factory.requests) == 1
    assert use_case_factory.requests[0].commands[0].idempotency_key == uuid5(
        response.run_id, "create_tasks:0"
    )


# ---------------------------------------------------------------------------
# 失败路径：run 失败也要完成 pending 消息
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_failed_run_still_finishes_pending_message():
    factory = ConversationServiceFactory(execution=make_execution())

    response = await run_orchestration(
        factory=factory,
        gateway=FailingGateway(),
    )

    assert response.status == AgentRunStatus.FAILED
    assert response.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert response.text is None
    finish_request = factory.services[2].finish_calls[0][1]
    assert finish_request.content is None
    assert finish_request.run_status == "failed"
    assert finish_request.stop_reason == "internal_error"
