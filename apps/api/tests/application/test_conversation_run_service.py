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

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4, uuid5

import pytest

from app.agent.protocol import LLMFunctionCall, LLMMessage, LLMRequest, LLMResponse
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.modules.assistant.application.service import conversation_run_service
from app.modules.assistant.application.service.conversation_run_service import (
    _MAX_HISTORY_MESSAGES,
    _MAX_HISTORY_TURNS,
    run_conversation_assistant,
)
from app.modules.assistant.schema.schemas import AgentRunRequest
from app.modules.assistant.tools.create_tasks import CreateTasksExecution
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


class CancellingGateway:
    """在第 cancel_at 次 generate 时抛出 CancelledError。"""

    def __init__(self, *steps: LLMResponse, cancel_at: int) -> None:
        self._steps = list(steps)
        self.cancel_at = cancel_at
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if len(self.requests) == self.cancel_at:
            raise asyncio.CancelledError()
        index = min(len(self.requests) - 1, len(self._steps) - 1)
        return self._steps[index]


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


class CancellingUseCaseFactory:
    """业务请求已发出，但执行中被取消。"""

    def __init__(self) -> None:
        self.requests: list[CreateTasksAndScheduleRequest] = []

    @asynccontextmanager
    async def __call__(self):
        async def use_case(request: CreateTasksAndScheduleRequest):
            self.requests.append(request)
            raise asyncio.CancelledError()

        yield use_case


class FakeConversationService:
    def __init__(
        self,
        *,
        execution: BeginRunResult,
        history: list[Message],
        begin_error: Exception | None = None,
        load_error: Exception | None = None,
        finish_error: Exception | None = None,
    ) -> None:
        self.execution = execution
        self.history = history
        self.begin_error = begin_error
        self.load_error = load_error
        self.finish_error = finish_error
        self.begin_calls: list[tuple] = []
        self.load_calls: list[tuple] = []
        self.finish_calls: list[tuple] = []

    async def begin_run(self, *, conversation_id, user_id, content):
        self.begin_calls.append((conversation_id, user_id, content))
        if self.begin_error is not None:
            raise self.begin_error
        return self.execution

    async def load_run_history(self, *, execution, limit):
        self.load_calls.append((execution, limit))
        if self.load_error is not None:
            raise self.load_error
        return self.history

    async def finish_run(self, *, execution, request):
        self.finish_calls.append((execution, request))
        if self.finish_error is not None:
            raise self.finish_error


class ConversationServiceFactory:
    """每次调用返回独立 Session / Service，并记录全部实例。"""

    def __init__(
        self,
        *,
        execution: BeginRunResult,
        history: list[Message] | None = None,
        begin_error: Exception | None = None,
        load_error: Exception | None = None,
        finish_error: Exception | None = None,
    ) -> None:
        self.execution = execution
        self.history = history or []
        self.begin_error = begin_error
        self.load_error = load_error
        self.finish_error = finish_error
        self.services: list[FakeConversationService] = []

    @asynccontextmanager
    async def __call__(self):
        service = FakeConversationService(
            execution=self.execution,
            history=self.history,
            begin_error=self.begin_error,
            load_error=self.load_error,
            finish_error=self.finish_error,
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


# ---------------------------------------------------------------------------
# D.5.1：上下文准备失败时的编排边界
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_begin_run_failure_never_calls_finish_run():
    factory = ConversationServiceFactory(
        execution=make_execution(),
        begin_error=RuntimeError("begin failed"),
    )
    gateway = RecordingGateway(text_reply())

    with pytest.raises(RuntimeError, match="begin failed"):
        await run_orchestration(factory=factory, gateway=gateway)

    # begin_run 在异常处理范围之外，失败后不会进入 finish_run
    assert len(factory.services) == 1
    assert len(factory.services[0].begin_calls) == 1
    assert all(service.finish_calls == [] for service in factory.services)
    assert all(service.load_calls == [] for service in factory.services)
    assert gateway.requests == []


@pytest.mark.asyncio
async def test_load_history_failure_saves_failed_without_calling_gateway():
    execution = make_execution()
    factory = ConversationServiceFactory(
        execution=execution,
        load_error=RuntimeError("history db down"),
    )
    gateway = RecordingGateway(text_reply())

    response = await run_orchestration(factory=factory, gateway=gateway)

    # Gateway 未被调用，且失败状态已通过 finish_run 落库
    assert gateway.requests == []
    assert response.status == AgentRunStatus.FAILED
    assert response.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert response.text == "暂时无法处理你的请求，请稍后重试。"
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "failed"
    assert finish_request.stop_reason == "internal_error"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target",
    ["select_complete_turns", "build_conversation_history"],
)
async def test_context_preparation_failure_saves_failed(monkeypatch, target):
    execution = make_execution()
    factory = ConversationServiceFactory(execution=execution)
    gateway = RecordingGateway(text_reply())

    def boom(*args, **kwargs):
        raise RuntimeError(f"{target} failed")

    monkeypatch.setattr(conversation_run_service, target, boom)

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert gateway.requests == []
    assert response.status == AgentRunStatus.FAILED
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "failed"


@pytest.mark.asyncio
async def test_failed_response_keeps_original_run_id():
    execution = make_execution()
    factory = ConversationServiceFactory(
        execution=execution,
        load_error=RuntimeError("history db down"),
    )
    gateway = RecordingGateway(text_reply())

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.run_id == execution.run_id
    assert factory.services[-1].finish_calls[0][0].run_id == execution.run_id


@pytest.mark.asyncio
async def test_failed_response_business_state_is_not_attempted():
    factory = ConversationServiceFactory(
        execution=make_execution(),
        load_error=RuntimeError("history db down"),
    )
    gateway = RecordingGateway(text_reply())

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.business_state == "not_attempted"
    assert response.business_result is None
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.business_state == "not_attempted"


@pytest.mark.asyncio
async def test_finish_run_failure_does_not_return_success_response():
    factory = ConversationServiceFactory(
        execution=make_execution(),
        finish_error=RuntimeError("persist failed"),
    )
    gateway = RecordingGateway(text_reply("本轮回答"))

    with pytest.raises(RuntimeError, match="persist failed"):
        await run_orchestration(factory=factory, gateway=gateway)

    assert factory.services[-1].finish_calls


# ---------------------------------------------------------------------------
# D.5.2：run_assistant 抛错时按执行对象还原业务结果
# ---------------------------------------------------------------------------


def make_business_result(
    *,
    status: str = "completed",
    state: str = "created",
) -> CreateTasksAndScheduleResult:
    command = CreateTaskCommand(
        data=TaskCreate(title="学习 Python", estimated_minutes=120),
        idempotency_key=uuid4(),
        request_hash="test-hash",
    )
    return CreateTasksAndScheduleResult(
        status=status,
        creations=(
            TaskCreationOutcome(
                command=command,
                task_id=uuid4(),
                state=state,
            ),
        ),
        scheduling_state="succeeded",
    )


def install_failing_run_assistant(
    monkeypatch,
    *,
    with_request: bool = False,
    result: CreateTasksAndScheduleResult | None = None,
) -> dict:
    calls: dict = {}

    async def fake(data, user_id, gateway, use_case_factory, **kwargs):
        calls["execution"] = kwargs["execution"]
        calls["conversation_history"] = kwargs["conversation_history"]
        target = kwargs["execution"]
        if with_request:
            target.request = CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(),
            )
        if result is not None:
            target.result = result
        raise RuntimeError("agent crashed")

    monkeypatch.setattr(conversation_run_service, "run_assistant", fake)
    return calls


@pytest.mark.asyncio
async def test_pre_execution_exception_is_not_attempted(monkeypatch):
    execution = make_execution()
    factory = ConversationServiceFactory(execution=execution)
    gateway = RecordingGateway(text_reply())
    calls = install_failing_run_assistant(monkeypatch)

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.status == AgentRunStatus.FAILED
    assert response.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert response.business_state == "not_attempted"
    assert response.business_result is None
    assert isinstance(calls["execution"], CreateTasksExecution)
    assert calls["execution"].run_id == execution.run_id
    assert calls["conversation_history"] == []
    assert gateway.requests == []
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.business_state == "not_attempted"


@pytest.mark.asyncio
async def test_request_started_without_result_is_unknown(monkeypatch):
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(text_reply())
    install_failing_run_assistant(monkeypatch, with_request=True)

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.business_state == "unknown"
    assert response.business_result is None
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.business_state == "unknown"
    assert finish_request.business_result is None


@pytest.mark.asyncio
async def test_exception_after_business_success_keeps_reported_result(monkeypatch):
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(text_reply())
    install_failing_run_assistant(
        monkeypatch,
        with_request=True,
        result=make_business_result(),
    )

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.status == AgentRunStatus.FAILED
    assert response.business_state == "reported"
    assert response.business_result["creations"][0]["state"] == "created"
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "failed"
    assert finish_request.business_state == "reported"
    assert finish_request.business_result == response.business_result


@pytest.mark.asyncio
async def test_partially_unknown_result_keeps_known_data(monkeypatch):
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(text_reply())
    install_failing_run_assistant(
        monkeypatch,
        with_request=True,
        result=make_business_result(status="unknown", state="unknown"),
    )

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.status == AgentRunStatus.FAILED
    assert response.business_state == "unknown"
    assert response.business_result["status"] == "unknown"
    assert response.business_result["creations"][0]["title"] == "学习 Python"
    assert response.business_result["creations"][0]["state"] == "unknown"
    assert response.business_result["creations"][0]["task_id"] is not None


@pytest.mark.asyncio
async def test_serialization_failure_reports_unknown_not_attempted(monkeypatch):
    from app.modules.assistant.application.service import run_service

    def broken_serialize(result):
        raise RuntimeError("serialize broken")

    monkeypatch.setattr(run_service, "serialize_result", broken_serialize)
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(text_reply())
    install_failing_run_assistant(
        monkeypatch,
        with_request=True,
        result=make_business_result(),
    )

    response = await run_orchestration(factory=factory, gateway=gateway)

    assert response.status == AgentRunStatus.FAILED
    assert response.business_state == "unknown"
    assert response.business_result is None
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.business_state == "unknown"


@pytest.mark.asyncio
async def test_exception_cleanup_does_not_repeat_agent_or_tools(monkeypatch):
    from app.modules.assistant.application.service import run_service

    real_run_assistant = run_service.run_assistant

    async def raising_wrapper(*args, **kwargs):
        await real_run_assistant(*args, **kwargs)
        raise RuntimeError("post-run crash")

    monkeypatch.setattr(conversation_run_service, "run_assistant", raising_wrapper)

    execution = make_execution()
    factory = ConversationServiceFactory(execution=execution)
    gateway = RecordingGateway(tool_call(), text_reply("已安排"))
    use_case_factory = RecordingUseCaseFactory()

    response = await run_orchestration(
        factory=factory,
        gateway=gateway,
        use_case_factory=use_case_factory,
    )

    # 异常收尾只读取执行对象，不重新调用 Agent，也不重新执行工具
    assert len(gateway.requests) == 2
    assert len(use_case_factory.requests) == 1
    assert use_case_factory.requests[0].commands[0].idempotency_key == uuid5(
        execution.run_id, "create_tasks:0"
    )
    assert response.status == AgentRunStatus.FAILED
    assert response.business_state == "reported"
    assert response.business_result is not None


# ---------------------------------------------------------------------------
# D.5.3：取消后落库并继续传播 CancelledError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancellation_during_history_read_is_not_attempted():
    execution = make_execution()
    factory = ConversationServiceFactory(
        execution=execution,
        load_error=asyncio.CancelledError(),
    )
    gateway = RecordingGateway(text_reply())

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(factory=factory, gateway=gateway)

    assert gateway.requests == []
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "stopped"
    assert finish_request.stop_reason == "run_cancelled"
    assert finish_request.business_state == "not_attempted"
    assert finish_request.content is None


@pytest.mark.asyncio
async def test_cancellation_on_first_inference_is_not_attempted():
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = CancellingGateway(cancel_at=1)
    use_case_factory = RecordingUseCaseFactory()

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(
            factory=factory,
            gateway=gateway,
            use_case_factory=use_case_factory,
        )

    assert len(gateway.requests) == 1
    assert use_case_factory.requests == []
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "stopped"
    assert finish_request.stop_reason == "run_cancelled"
    assert finish_request.business_state == "not_attempted"
    assert finish_request.business_result is None


@pytest.mark.asyncio
async def test_cancellation_during_business_request_is_unknown():
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = RecordingGateway(tool_call(), text_reply())
    use_case_factory = CancellingUseCaseFactory()

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(
            factory=factory,
            gateway=gateway,
            use_case_factory=use_case_factory,
        )

    assert len(gateway.requests) == 1
    assert len(use_case_factory.requests) == 1
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "stopped"
    assert finish_request.stop_reason == "run_cancelled"
    assert finish_request.business_state == "unknown"
    assert finish_request.business_result is None


@pytest.mark.asyncio
async def test_cancellation_after_business_success_keeps_reported_result():
    execution = make_execution()
    factory = ConversationServiceFactory(execution=execution)
    gateway = CancellingGateway(tool_call(), cancel_at=2)
    use_case_factory = RecordingUseCaseFactory()

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(
            factory=factory,
            gateway=gateway,
            use_case_factory=use_case_factory,
        )

    assert len(gateway.requests) == 2
    assert len(use_case_factory.requests) == 1
    assert use_case_factory.requests[0].commands[0].idempotency_key == uuid5(
        execution.run_id, "create_tasks:0"
    )
    finish_request = factory.services[-1].finish_calls[0][1]
    assert finish_request.run_status == "stopped"
    assert finish_request.stop_reason == "run_cancelled"
    assert finish_request.business_state == "reported"
    assert finish_request.business_result["creations"][0]["state"] == "created"


@pytest.mark.asyncio
async def test_cancellation_still_propagates_after_successful_cleanup():
    factory = ConversationServiceFactory(execution=make_execution())
    gateway = CancellingGateway(cancel_at=1)

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(factory=factory, gateway=gateway)

    assert len(factory.services[-1].finish_calls) == 1


@pytest.mark.asyncio
async def test_cancellation_still_propagates_when_cleanup_fails():
    factory = ConversationServiceFactory(
        execution=make_execution(),
        finish_error=RuntimeError("persist failed"),
    )
    gateway = CancellingGateway(cancel_at=1)

    with pytest.raises(asyncio.CancelledError):
        await run_orchestration(factory=factory, gateway=gateway)

    assert len(factory.services[-1].finish_calls) == 1


@pytest.mark.asyncio
async def test_task_cancel_finishes_run_and_propagates_cancellation():
    started = asyncio.Event()
    factory = ConversationServiceFactory(execution=make_execution())

    class WaitingGateway:
        async def generate(self, request: LLMRequest) -> LLMResponse:
            started.set()
            await asyncio.Event().wait()
            raise AssertionError("已取消的请求不应返回")

    task = asyncio.create_task(run_orchestration(factory=factory, gateway=WaitingGateway()))
    try:
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel("用户取消")
        with pytest.raises(asyncio.CancelledError, match="用户取消"):
            await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    assert task.cancelled()
    finish_request = factory.services[-1].finish_calls[0][1]
    assert (finish_request.run_status, finish_request.stop_reason) == (
        "stopped", "run_cancelled"
    )
    assert finish_request.business_state == "not_attempted"


@pytest.mark.asyncio
async def test_cancellation_cleanup_timeout_propagates_original_cancellation(
    monkeypatch, caplog,
):
    execution = make_execution()
    factory = ConversationServiceFactory(execution=execution)
    cleanup_cancelled = asyncio.Event()

    async def blocked_finish(self, *, execution, request):
        self.finish_calls.append((execution, request))
        try:
            await asyncio.Event().wait()
        finally:
            cleanup_cancelled.set()

    monkeypatch.setattr(FakeConversationService, "finish_run", blocked_finish)
    monkeypatch.setattr(conversation_run_service, "_CANCELLATION_CLEANUP_TIMEOUT_SECONDS", 0.01)

    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(
            run_orchestration(factory=factory, gateway=CancellingGateway(cancel_at=1)),
            timeout=1,
        )

    assert cleanup_cancelled.is_set()
    assert len(factory.services[-1].finish_calls) == 1
    assert "取消收尾失败" in caplog.text
    assert str(execution.run_id) in caplog.text


@pytest.mark.asyncio
async def test_normal_finish_failure_does_not_rerun_agent(caplog):
    factory = ConversationServiceFactory(
        execution=make_execution(),
        finish_error=RuntimeError("persist failed"),
    )
    gateway = RecordingGateway(tool_call(), text_reply("已安排"))
    use_case_factory = RecordingUseCaseFactory()

    with pytest.raises(RuntimeError, match="persist failed"):
        await run_orchestration(
            factory=factory,
            gateway=gateway,
            use_case_factory=use_case_factory,
        )

    assert len(gateway.requests) == 2
    assert len(use_case_factory.requests) == 1
    assert len(factory.services[-1].finish_calls) == 1
    assert "运行收尾失败" in caplog.text
    assert str(factory.execution.run_id) in caplog.text
