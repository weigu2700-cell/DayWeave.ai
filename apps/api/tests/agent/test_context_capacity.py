import pytest

from app.agent.context.execution_context import ExecutionContext
from app.agent.context.errors import ContextCapacityExceededError
from app.agent.context.history import ContextHistory
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.agent.protocol import (
    LLMFunctionCall,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    LLMReplayItem,
    LLMToolDefinition,
    LLMToolResult,
    TokenUsage,
)
from tests.agent._execution_context import TEST_CONTEXT


def call(call_id: str) -> LLMFunctionCall:
    return LLMFunctionCall(call_id=call_id, name="f", arguments="{}")


def result(call_id: str) -> LLMToolResult:
    return LLMToolResult(call_id=call_id, output=f"out:{call_id}")


def replay() -> LLMReplayItem:
    return LLMReplayItem(payload={"type": "message"})


def response(
    *items: LLMFunctionCall | LLMReplayItem,
    usage: TokenUsage | None = None,
) -> LLMResponse:
    return LLMResponse(
        response_id="resp",
        model="test-model",
        status="completed",
        text="",
        usage=usage,
        output_items=list(items),
    )


class FakeGateway:
    def __init__(self, *responses: LLMResponse) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return self._responses.pop(0)


class FakeExecutor:
    async def execute(self, function_call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        return result(function_call.call_id)


def make_request(history: list | None = None) -> LLMRequest:
    return LLMRequest(
        input_text="继续",
        tools=[LLMToolDefinition(name="f", description="测试工具", parameters={})],
        history=history if history is not None else [],
    )


# ---------------------------------------------------------------------------
# 容量正常 / 容量边界
# ---------------------------------------------------------------------------


def test_history_below_capacity_is_allowed():
    context = ContextHistory([call("c1"), result("c1")])
    context.ensure_within_limit(3)


def test_history_at_capacity_is_allowed():
    context = ContextHistory([call("c1"), result("c1")])
    context.ensure_within_limit(2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "max_items",
    [4, 3],
    ids=["below_capacity", "at_capacity"],
)
async def test_run_continues_when_history_within_capacity(max_items: int):
    gateway = FakeGateway(response(call("c1")), response(replay()))
    runtime = AgentRuntime(gateway, FakeExecutor())

    # 初始 1 项，本轮追加 2 项后为 3 项：小于或等于限制都应继续。
    agent_result = await runtime.run(
        make_request([replay()]),
        context=TEST_CONTEXT,
        max_rounds=2,
        max_history_items=max_items,
    )

    assert agent_result.status == AgentRunStatus.COMPLETED
    assert agent_result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert len(gateway.requests) == 2


# ---------------------------------------------------------------------------
# 容量超限 / 初始历史超限
# ---------------------------------------------------------------------------


def test_history_over_capacity_raises_capacity_error():
    context = ContextHistory([call("c1"), result("c1")])

    with pytest.raises(ContextCapacityExceededError):
        context.ensure_within_limit(1)


@pytest.mark.asyncio
async def test_initial_history_over_capacity_never_calls_gateway():
    gateway = FakeGateway()
    runtime = AgentRuntime(gateway, FakeExecutor())
    request = make_request([call("c1"), result("c1")])

    agent_result = await runtime.run(request, context=TEST_CONTEXT, max_history_items=1)

    assert gateway.requests == []
    assert agent_result.status == AgentRunStatus.STOPPED
    assert agent_result.stop_reason == AgentStopReason.CONTEXT_CAPACITY_EXCEEDED
    assert request.history == [call("c1"), result("c1")]


# ---------------------------------------------------------------------------
# 执行过程中超限 / 统计保留 / 历史保护
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_capacity_exceeded_during_run_skips_next_model_request():
    gateway = FakeGateway(response(call("c1")))
    runtime = AgentRuntime(gateway, FakeExecutor())
    # 初始 2 项，本轮追加 2 项后为 4 项，超过上限 3。
    request = make_request([replay(), replay()])

    agent_result = await runtime.run(
        request,
        context=TEST_CONTEXT,
        max_rounds=3,
        max_history_items=3,
    )

    assert len(gateway.requests) == 1
    assert gateway.requests[0].history == [replay(), replay()]
    assert agent_result.status == AgentRunStatus.STOPPED
    assert agent_result.stop_reason == AgentStopReason.CONTEXT_CAPACITY_EXCEEDED
    # 历史项未被裁剪或修改。
    assert request.history == [replay(), replay()]


@pytest.mark.asyncio
async def test_completed_round_stats_are_preserved_on_capacity_stop():
    usage = TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15)
    gateway = FakeGateway(response(call("c1"), usage=usage))
    runtime = AgentRuntime(gateway, FakeExecutor())

    agent_result = await runtime.run(
        make_request([replay(), replay()]),
        context=TEST_CONTEXT,
        max_rounds=3,
        max_history_items=3,
    )

    assert agent_result.stop_reason == AgentStopReason.CONTEXT_CAPACITY_EXCEEDED
    assert agent_result.stats.round_count == 1
    assert agent_result.stats.tool_call_count == 1
    assert agent_result.stats.usage_reported_rounds == 1
    assert agent_result.stats.known_usage == usage


# ---------------------------------------------------------------------------
# 非法容量参数
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("max_items", [0, -1, True, False, 1.5, "2", None])
async def test_invalid_capacity_argument_is_rejected(max_items):
    gateway = FakeGateway()
    runtime = AgentRuntime(gateway, FakeExecutor())

    with pytest.raises(ValueError, match="历史容量必须是正整数"):
        await runtime.run(make_request(), context=TEST_CONTEXT, max_history_items=max_items)

    assert gateway.requests == []


# ---------------------------------------------------------------------------
# 容量运算 review：会话历史 + 运行历史 <= 上限
# ---------------------------------------------------------------------------


def conversation_messages(count: int) -> list[LLMMessage]:
    return [
        LLMMessage(
            role="user" if index % 2 == 0 else "assistant",
            content=f"历史消息 {index}",
        )
        for index in range(count)
    ]


def replay_history(count: int) -> list[LLMReplayItem]:
    return [replay() for _ in range(count)]


def make_request_with_conversation(
    history: list,
    conversation_count: int,
) -> LLMRequest:
    return make_request(history).model_copy(
        update={"conversation_history": conversation_messages(conversation_count)}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "conversation_count, history_count, allowed",
    [
        (0, 128, True),
        (20, 108, True),
        (20, 109, False),
        (129, 0, False),
        (128, 0, True),
    ],
    ids=[
        "0+128-allowed",
        "20+108-allowed",
        "20+109-stopped",
        "129-before-first-call-stopped",
        "128-initial-check-passed",
    ],
)
async def test_capacity_counts_session_plus_run_history(
    conversation_count: int,
    history_count: int,
    allowed: bool,
):
    gateway = FakeGateway(response(replay()))
    runtime = AgentRuntime(gateway, FakeExecutor())
    request = make_request_with_conversation(
        replay_history(history_count),
        conversation_count,
    )

    result = await runtime.run(
        request,
        context=TEST_CONTEXT,
        max_rounds=1,
        max_history_items=128,
    )

    if allowed:
        assert result.status == AgentRunStatus.COMPLETED
        assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
        assert len(gateway.requests) == 1
    else:
        assert result.status == AgentRunStatus.STOPPED
        assert result.stop_reason == AgentStopReason.CONTEXT_CAPACITY_EXCEEDED
        assert gateway.requests == []


@pytest.mark.asyncio
async def test_capacity_stops_next_round_after_three_items_appended():
    gateway = FakeGateway(response(call("c1"), replay()))
    runtime = AgentRuntime(gateway, FakeExecutor())
    # 会话历史 126 项；本轮追加调用、结果、replay 共 3 项 => 129 > 128
    request = make_request_with_conversation([], 126)

    result = await runtime.run(
        request,
        context=TEST_CONTEXT,
        max_rounds=2,
        max_history_items=128,
    )

    assert len(gateway.requests) == 1
    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.CONTEXT_CAPACITY_EXCEEDED
    assert result.stats.round_count == 1
