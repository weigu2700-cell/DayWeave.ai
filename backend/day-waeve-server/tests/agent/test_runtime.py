import inspect

import pytest
from pydantic import ValidationError

from app.agent.context.execution_context import ExecutionContext
from app.agent.budget.policy import BudgetPolicy
from app.agent.budget.errors import ToolCallBudgetExceededError
from app.agent.context.errors import ContextIntegrityError
from app.agent.context.history import ContextHistory
from app.agent.gateway.errors import LLMErrorCode, LLMGatewayError
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import (
    AgentRunResult,
    AgentRunStatus,
    AgentRunStats,
    AgentStopReason,
)
from app.agent.protocol import (
    LLMContextItem,
    LLMFunctionCall,
    LLMRequest,
    LLMResponse,
    LLMReplayItem,
    LLMToolDefinition,
    LLMToolResult,
    TokenUsage,
)
from tests.agent._execution_context import TEST_CONTEXT


class FakeGateway:
    """按预置顺序返回响应，并记录每次收到的请求。"""

    def __init__(self, *responses: LLMResponse) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError("网关收到超出预期的调用")
        return self._responses.pop(0)


class RaisingGateway:
    """每次调用都抛出指定网关错误。"""

    def __init__(self, error: LLMGatewayError) -> None:
        self._error = error
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        raise self._error


class SequenceGateway:
    """先按预置响应返回，最后抛出预置的网关错误。"""

    def __init__(self, *steps: LLMResponse | LLMGatewayError) -> None:
        self._steps = list(steps)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self._steps:
            raise AssertionError("网关收到超出预期的调用")
        step = self._steps.pop(0)
        if isinstance(step, LLMGatewayError):
            raise step
        return step


class FakeExecutor:
    """记录工具调用，并按 call_id 返回可预测的工具结果。"""

    def __init__(self, outputs: dict[str, str] | None = None) -> None:
        self.calls: list[LLMFunctionCall] = []
        self._outputs = outputs or {}

    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        self.calls.append(call)
        return LLMToolResult(
            call_id=call.call_id,
            output=self._outputs.get(call.call_id, f"ok:{call.call_id}"),
        )


class MismatchedExecutor:
    """返回与 call_id 不匹配的工具结果，用于验证错误不会被吞掉。"""

    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        return LLMToolResult(call_id="unexpected", output="x")


def make_replay(replay_type: str = "message") -> LLMReplayItem:
    return LLMReplayItem(payload={"type": replay_type})


def make_text_response(
        text: str = "完成",
        *,
        status: str | None = "completed",
        response_id: str = "resp_text",
) -> LLMResponse:
    return LLMResponse(
        response_id=response_id,
        model="test-model",
        status=status,
        text=text,
        output_items=[make_replay()],
    )


def make_call_response(
        *call_ids: str,
        response_id: str = "resp_call",
) -> LLMResponse:
    return LLMResponse(
        response_id=response_id,
        model="test-model",
        status="completed",
        text="",
        output_items=[
            LLMFunctionCall(call_id=call_id, name="f", arguments="{}")
            for call_id in call_ids
        ],
    )


def make_mixed_response() -> LLMResponse:
    return LLMResponse(
        response_id="resp_mixed",
        model="test-model",
        status="completed",
        text="",
        output_items=[
            make_replay(),
            LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
            make_replay(),
            LLMFunctionCall(call_id="c2", name="g", arguments="{}"),
        ],
    )


def make_request(
        history: list[LLMContextItem] | None = None,
) -> LLMRequest:
    return LLMRequest(
        input_text="继续",
        tools=[LLMToolDefinition(name=name, description="测试工具", parameters={}) for name in ("f", "g")],
        history=history if history is not None else [],
    )


# ---------------------------------------------------------------------------
# run_round
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_round_executes_each_function_call():
    gateway = FakeGateway(make_call_response("c1", "c2"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)
    request = make_request()

    response, results = await runtime.run_round(request, context=TEST_CONTEXT)

    assert response.response_id == "resp_call"
    assert [call.call_id for call in executor.calls] == ["c1", "c2"]
    assert [result.call_id for result in results] == ["c1", "c2"]
    assert gateway.requests == [request]


@pytest.mark.asyncio
async def test_run_round_returns_empty_results_without_function_calls():
    gateway = FakeGateway(make_text_response())
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    response, results = await runtime.run_round(make_request(), context=TEST_CONTEXT)

    assert response.text == "完成"
    assert results == []
    assert executor.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["failed", "incomplete", None])
async def test_run_round_rejects_non_completed_status(status: str | None):
    response = make_call_response("c1").model_copy(update={"status": status})
    gateway = FakeGateway(response)
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    with pytest.raises(RuntimeError, match="模型响应未正常完成"):
        await runtime.run_round(make_request(), context=TEST_CONTEXT)

    assert executor.calls == []


@pytest.mark.asyncio
async def test_run_round_rejects_tool_calls_when_not_allowed():
    gateway = FakeGateway(make_call_response("c1"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    with pytest.raises(RuntimeError, match="模型调用预算耗尽"):
        await runtime.run_round(make_request(), context=TEST_CONTEXT, allow_tool_calls=False)

    assert executor.calls == []


# ---------------------------------------------------------------------------
# merge_round_history
# ---------------------------------------------------------------------------


def test_merge_round_history_interleaves_results_in_output_order():
    response = make_mixed_response()
    # 故意倒置工具结果的传入顺序，验证按 call_id 查找而非靠位置对齐。
    tools = [
        LLMToolResult(call_id="c2", output="r2"),
        LLMToolResult(call_id="c1", output="r1"),
    ]

    history = ContextHistory.merge_round_history(response, tools)

    assert [item.kind for item in history] == [
        "replay", "function_call", "tool_result",
        "replay", "function_call", "tool_result",
    ]
    assert [getattr(item, "call_id", None) for item in history] == [
        None, "c1", "c1", None, "c2", "c2",
    ]
    assert history[2].output == "r1"
    assert history[5].output == "r2"


def test_merge_round_history_raises_on_function_call_without_result():
    response = make_call_response("c1", "c2")  # c2 没有对应工具结果

    with pytest.raises(ContextIntegrityError, match="缺少对应工具结果: c2"):
        ContextHistory.merge_round_history(
            response, [LLMToolResult(call_id="c1", output="r1")]
        )


def test_merge_round_history_rejects_unmatched_tool_results():
    with pytest.raises(ContextIntegrityError, match="没有对应调用"):
        ContextHistory.merge_round_history(
            make_text_response(),
            [LLMToolResult(call_id="orphan", output="x")],
        )


def test_merge_round_history_preserves_reasoning_and_message_replays():
    response = LLMResponse(
        response_id="resp_replays",
        model="test-model",
        status="completed",
        text="",
        output_items=[
            make_replay("reasoning"),
            LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
            make_replay("message"),
        ],
    )

    history = ContextHistory.merge_round_history(
        response, [LLMToolResult(call_id="c1", output="r1")]
    )

    assert [item.kind for item in history] == [
        "replay", "function_call", "tool_result", "replay",
    ]
    assert [getattr(item, "payload", {}).get("type") for item in history] == [
        "reasoning", None, None, "message",
    ]


def test_merge_round_history_is_staticmethod():
    raw = inspect.getattr_static(ContextHistory, "merge_round_history")

    assert isinstance(raw, staticmethod)


# ---------------------------------------------------------------------------
# merge_usage
# ---------------------------------------------------------------------------


def make_usage(
        input_tokens: int = 10,
        output_tokens: int = 2,
        total_tokens: int = 12,
) -> TokenUsage:
    return TokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )


def test_merge_usage_is_staticmethod():
    raw = inspect.getattr_static(AgentRuntime, "merge_usage")

    assert isinstance(raw, staticmethod)


def test_merge_usage_returns_none_when_both_missing():
    assert AgentRuntime.merge_usage(None, None) is None


def test_merge_usage_takes_single_side_when_other_missing():
    accumulated = make_usage(10, 2, 12)
    current = make_usage(7, 3, 10)

    left = AgentRuntime.merge_usage(accumulated, None)
    right = AgentRuntime.merge_usage(None, current)

    assert left == accumulated
    assert right == current
    # 返回副本，避免后续统计与某一轮响应共享同一对象。
    assert left is not accumulated
    assert right is not current
    assert left is not right


def test_merge_usage_sums_all_token_fields():
    accumulated = make_usage(10, 2, 12)
    current = make_usage(7, 3, 10)

    merged = AgentRuntime.merge_usage(accumulated, current)

    assert merged == make_usage(17, 5, 22)
    # 不应修改入参。
    assert accumulated == make_usage(10, 2, 12)
    assert current == make_usage(7, 3, 10)


def test_merge_usage_is_associative():
    a = make_usage(1, 1, 2)
    b = make_usage(2, 3, 5)
    c = make_usage(4, 4, 8)

    left = AgentRuntime.merge_usage(AgentRuntime.merge_usage(a, b), c)
    right = AgentRuntime.merge_usage(a, AgentRuntime.merge_usage(b, c))

    assert left == right == make_usage(7, 8, 15)


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_delegates_to_run_round_each_round(monkeypatch):
    """多轮循环复用 run_round，不重复实现其中的校验与执行逻辑。"""
    gateway = FakeGateway(
        make_call_response("c1"),
        make_call_response("c2"),
        make_text_response(),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())
    recorded: list[bool] = []
    real_run_round = AgentRuntime.run_round

    async def spy(self, request, *, stats=None, allow_tool_calls=True, policy=None, run_timeout=None, context: ExecutionContext):
        recorded.append(allow_tool_calls)
        return await real_run_round(
            self, request, stats=stats, allow_tool_calls=allow_tool_calls, policy=policy, run_timeout=run_timeout,
            context=context,
        )

    monkeypatch.setattr(AgentRuntime, "run_round", spy)

    await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3)

    assert recorded == [True, True, False]


@pytest.mark.asyncio
async def test_run_returns_first_response_when_no_tool_calls():
    gateway = FakeGateway(make_text_response("答案"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)
    seed = [make_replay()]
    request = make_request(seed)
    original_history = request.history

    result = await runtime.run(request, context=TEST_CONTEXT)

    assert result.status == "completed"
    assert result.final_response.text == "答案"
    assert result.stats.round_count == 1
    assert result.stats.tool_call_count == 0
    assert len(gateway.requests) == 1
    assert executor.calls == []
    assert request.history is original_history


@pytest.mark.asyncio
async def test_run_accumulates_history_without_mutating_caller_request():
    seed = [make_replay()]
    request = make_request(seed)
    gateway = FakeGateway(
        make_call_response("c1", response_id="r1"),
        make_call_response("c2", response_id="r2"),
        make_text_response("最终答案", response_id="r3"),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(request, context=TEST_CONTEXT, max_rounds=3)

    assert result.final_response.response_id == "r3"
    assert result.final_response.text == "最终答案"
    assert [call.call_id for call in executor.calls] == ["c1", "c2"]
    assert len(gateway.requests) == 3

    # 每轮请求携带独立的历史快照，逐轮累积且不污染调用方。
    assert gateway.requests[0].history == seed
    assert [item.kind for item in gateway.requests[1].history] == [
        "replay", "function_call", "tool_result",
    ]
    assert [item.kind for item in gateway.requests[2].history] == [
        "replay", "function_call", "tool_result",
        "function_call", "tool_result",
    ]
    assert request.history == seed
    assert gateway.requests[0].history is not request.history
    assert gateway.requests[0].history is not gateway.requests[1].history


@pytest.mark.asyncio
async def test_run_disables_tool_choice_on_final_round():
    gateway = FakeGateway(
        make_call_response("c1"),
        make_call_response("c2"),
        make_text_response(),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3)

    assert [req.tool_choice for req in gateway.requests] == [
        "auto", "auto", "none",
    ]


@pytest.mark.asyncio
async def test_run_respects_caller_tool_choice_on_early_rounds():
    gateway = FakeGateway(make_call_response("c1"), make_text_response())
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)
    request = make_request()
    request.tool_choice = "none"

    result = await runtime.run(request, context=TEST_CONTEXT, max_rounds=2)

    assert result.status == AgentRunStatus.FAILED
    assert result.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert [req.tool_choice for req in gateway.requests] == ["none"]
    assert executor.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("max_rounds", [0, -1, True, False, 1.5, "2", None])
async def test_run_rejects_invalid_round_budget(max_rounds):
    gateway = FakeGateway()
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    with pytest.raises(ValueError, match="最大调用轮数"):
        await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=max_rounds)

    assert gateway.requests == []


@pytest.mark.asyncio
async def test_run_returns_stopped_result_when_budget_exhausted_on_final_round():
    """最后一轮不再允许工具调用：预算耗尽时返回停止结果，不执行工具。"""
    gateway = FakeGateway(make_call_response("c1"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=1)

    assert result.status == "stopped"
    assert result.stop_reason == "round_budget_exhausted"
    assert result.final_response is None
    assert result.stats.round_count == 1
    assert result.stats.tool_call_count == 0
    assert len(gateway.requests) == 1
    assert executor.calls == []


@pytest.mark.asyncio
async def test_run_stops_at_budget_even_when_model_keeps_calling_tools():
    gateway = FakeGateway(
        make_call_response("c1"),
        make_call_response("c2"),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.status == "stopped"
    assert result.stop_reason == "round_budget_exhausted"
    assert result.final_response is None
    assert [call.call_id for call in executor.calls] == ["c1"]
    assert len(gateway.requests) == 2
    assert result.stats.round_count == 2
    assert result.stats.tool_call_count == 1


@pytest.mark.asyncio
async def test_run_keeps_stats_when_stopped_at_budget():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(10, 2, 12)}),
        make_call_response("c2").model_copy(update={"usage": make_usage(5, 1, 6)}),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.stats.round_count == 2
    assert result.stats.tool_call_count == 1
    assert result.stats.usage_reported_rounds == 2
    assert result.stats.known_usage == make_usage(15, 3, 18)


@pytest.mark.asyncio
async def test_run_returns_failed_result_when_model_not_completed():
    gateway = FakeGateway(make_text_response("incomplete", status="incomplete"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT)

    assert result.status == "failed"
    assert result.stop_reason == "model_not_completed"
    assert result.final_response is None
    assert result.stats.round_count == 1
    assert executor.calls == []


@pytest.mark.asyncio
async def test_run_keeps_earlier_stats_when_model_not_completed_later():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(10, 2, 12)}),
        make_text_response("incomplete", status="incomplete").model_copy(
            update={"usage": make_usage(5, 1, 6)}
        ),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.status == "failed"
    assert result.stop_reason == "model_not_completed"
    assert result.final_response is None
    assert result.stats.round_count == 2
    assert result.stats.tool_call_count == 1
    assert result.stats.usage_reported_rounds == 2
    assert result.stats.known_usage == make_usage(15, 3, 18)


@pytest.mark.asyncio
async def test_run_returns_context_integrity_error_for_missing_tool_result():
    gateway = FakeGateway(make_call_response("c1"))
    runtime = AgentRuntime(gateway, MismatchedExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.status == AgentRunStatus.FAILED
    assert result.stop_reason == AgentStopReason.CONTEXT_INTEGRITY_ERROR
    assert result.final_response is None
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_run_returns_failed_result_on_gateway_error():
    error = LLMGatewayError(LLMErrorCode.TIMEOUT, "请求超时")
    gateway = RaisingGateway(error)
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT)

    assert result.status == "failed"
    assert result.stop_reason == "gateway_error"
    assert result.final_response is None
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_run_keeps_earlier_stats_on_gateway_error():
    error = LLMGatewayError(LLMErrorCode.PROVIDER_ERROR, "服务异常")
    gateway = SequenceGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(10, 2, 12)}),
        error,
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.status == "failed"
    assert result.stop_reason == "gateway_error"
    assert result.final_response is None
    assert result.stats.round_count == 1
    assert result.stats.tool_call_count == 1
    assert result.stats.known_usage == make_usage(10, 2, 12)


# ---------------------------------------------------------------------------
# 1. AgentRunStats 定义
# ---------------------------------------------------------------------------


def test_agent_run_stats_definition_and_constraints():
    stats = AgentRunStats(
        round_count=3,
        tool_call_count=2,
        known_usage=make_usage(10, 2, 12),
        usage_reported_rounds=2,
    )

    assert stats.round_count == 3
    assert stats.tool_call_count == 2
    assert stats.known_usage == make_usage(10, 2, 12)
    assert stats.usage_reported_rounds == 2

    minimal = AgentRunStats(
        round_count=0, tool_call_count=0, usage_reported_rounds=0
    )
    assert minimal.known_usage is None

    with pytest.raises(ValidationError):
        AgentRunStats(round_count=-1, tool_call_count=0, usage_reported_rounds=0)
    with pytest.raises(ValidationError):
        AgentRunStats(round_count=0, tool_call_count=-1, usage_reported_rounds=0)
    with pytest.raises(ValidationError):
        AgentRunStats(round_count=0, tool_call_count=0, usage_reported_rounds=-1)


def test_agent_run_stats_instances_do_not_share_state():
    first = AgentRunStats(round_count=1, tool_call_count=0, usage_reported_rounds=0)
    second = AgentRunStats(round_count=2, tool_call_count=1, usage_reported_rounds=1)

    first.round_count = 99

    assert second.round_count == 2


# ---------------------------------------------------------------------------
# 2. AgentRunResult 定义
# ---------------------------------------------------------------------------


def test_agent_run_result_definition_and_constraints():
    response = make_text_response()
    stats = AgentRunStats(round_count=1, tool_call_count=0, usage_reported_rounds=0)

    result = AgentRunResult(
        status=AgentRunStatus.COMPLETED,
        stop_reason=AgentStopReason.NO_TOOL_CALLS,
        final_response=response,
        stats=stats,
    )

    assert result.status == "completed"
    assert result.stop_reason == "no_tool_calls"
    assert result.final_response.response_id == response.response_id
    assert result.stats.round_count == 1

    # 停止/失败的结果不需要最终模型响应。
    stopped = AgentRunResult(
        status=AgentRunStatus.STOPPED,
        stop_reason=AgentStopReason.ROUND_BUDGET_EXHAUSTED,
        stats=stats,
    )
    assert stopped.final_response is None

    for status, stop_reason in [
        ("unknown", "no_tool_calls"),
        ("completed", "unknown"),
    ]:
        with pytest.raises(ValidationError):
            AgentRunResult(
                status=status,  # type: ignore[arg-type]
                stop_reason=stop_reason,  # type: ignore[arg-type]
                final_response=response,
                stats=stats,
            )
    with pytest.raises(ValidationError):
        AgentRunResult(
            status=AgentRunStatus.COMPLETED,
            stop_reason=AgentStopReason.NO_TOOL_CALLS,
            final_response=response,
            stats=stats,
            unexpected="extra",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# 3. merge_usage 独立实现（见上方 merge_usage 小节）
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 4. 正确统计模型调用轮数
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_counts_every_model_call_round():
    gateway = FakeGateway(
        make_call_response("c1"),
        make_call_response("c2"),
        make_text_response("done"),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3)

    assert result.stats.round_count == 3
    assert len(gateway.requests) == 3


# ---------------------------------------------------------------------------
# 5. 正确统计工具调用次数
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_counts_tool_calls_across_all_rounds():
    gateway = FakeGateway(
        make_call_response("c1", "c2"),  # 2 次
        make_call_response("c3"),        # 1 次
        make_text_response("done"),      # 0 次
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3)

    assert result.stats.tool_call_count == 3
    assert len(executor.calls) == 3


# ---------------------------------------------------------------------------
# 6. 正确处理 usage 缺失
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_handles_partially_missing_usage():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(10, 2, 12)}),
        make_call_response("c2").model_copy(update={"usage": None}),
        make_text_response("done").model_copy(update={"usage": make_usage(5, 1, 6)}),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3)

    assert result.stats.known_usage == make_usage(15, 3, 18)
    assert result.stats.usage_reported_rounds == 2


@pytest.mark.asyncio
async def test_run_handles_all_missing_usage():
    gateway = FakeGateway(
        make_text_response("done").model_copy(update={"usage": None})
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT)

    assert result.stats.known_usage is None
    assert result.stats.usage_reported_rounds == 0


# ---------------------------------------------------------------------------
# 7. 最后一轮消耗没有被遗漏
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_includes_final_round_usage():
    final_response = make_text_response("done", response_id="final").model_copy(
        update={"usage": make_usage(7, 3, 10)}
    )
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(10, 2, 12)}),
        final_response,
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.final_response.response_id == "final"
    assert result.stats.known_usage == make_usage(17, 5, 22)
    assert result.stats.usage_reported_rounds == 2


# ---------------------------------------------------------------------------
# 8. 不同 Agent Run 的统计数据相互隔离
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_stats_are_isolated_between_runs():
    gateway = FakeGateway(
        make_text_response("first").model_copy(
            update={"usage": make_usage(10, 2, 12)}
        ),
        make_text_response("second").model_copy(
            update={"usage": make_usage(5, 1, 6)}
        ),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    first = await runtime.run(make_request(), context=TEST_CONTEXT)
    second = await runtime.run(make_request(), context=TEST_CONTEXT)

    assert first.stats.known_usage == make_usage(10, 2, 12)
    assert second.stats.known_usage == make_usage(5, 1, 6)
    assert first.stats.known_usage is not second.stats.known_usage

    first.stats.known_usage.input_tokens = 999

    assert second.stats.known_usage == make_usage(5, 1, 6)
    # known_usage 与响应中的 usage 不共享对象。
    assert first.final_response.usage == make_usage(10, 2, 12)


# ---------------------------------------------------------------------------
# 9. Token 预算
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("max_total_tokens", [-1, 0, True, False, 1.5, "2"])
async def test_run_rejects_invalid_token_budget(max_total_tokens):
    gateway = FakeGateway(make_text_response("完成"))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    with pytest.raises(ValueError, match="Token 总预算"):
        await runtime.run(make_request(), context=TEST_CONTEXT, max_total_tokens=max_total_tokens)

    assert gateway.requests == []
    assert executor.calls == []


@pytest.mark.asyncio
async def test_run_allows_model_and_tool_calls_within_token_budget():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(6, 2, 8)}),
        make_text_response("答案").model_copy(update={"usage": make_usage(6, 2, 8)}),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_total_tokens=100)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.final_response.text == "答案"
    assert [call.call_id for call in executor.calls] == ["c1"]
    assert len(gateway.requests) == 2
    assert result.stats.known_usage == make_usage(12, 4, 16)


@pytest.mark.asyncio
async def test_run_stops_before_tools_when_token_budget_exactly_exhausted():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(6, 2, 8)}),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_total_tokens=8)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.TOKEN_BUDGET_EXCEEDED
    assert executor.calls == []
    assert result.stats.round_count == 1
    assert result.stats.tool_call_count == 0
    assert result.stats.known_usage == make_usage(6, 2, 8)


@pytest.mark.asyncio
async def test_run_keeps_real_usage_when_one_round_overspends_budget():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(20, 10, 30)}),
    )
    runtime = AgentRuntime(gateway, FakeExecutor())

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_total_tokens=10)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.TOKEN_BUDGET_EXCEEDED
    assert result.stats.known_usage == make_usage(20, 10, 30)
    assert result.stats.known_usage.total_tokens == 30


@pytest.mark.asyncio
async def test_run_stops_before_tools_when_budget_exhausted_with_pending_calls():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": make_usage(6, 2, 8)}),
        make_call_response("c2").model_copy(update={"usage": make_usage(6, 2, 8)}),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=3, max_total_tokens=10)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.TOKEN_BUDGET_EXCEEDED
    assert [call.call_id for call in executor.calls] == ["c1"]
    assert result.stats.round_count == 2
    assert result.stats.tool_call_count == 1
    assert result.stats.known_usage == make_usage(12, 4, 16)


@pytest.mark.asyncio
async def test_run_stops_when_usage_missing_and_budget_enabled():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": None}),
        make_text_response("不应被调用"),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT, max_total_tokens=10)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.TOKEN_USAGE_UNAVAILABLE
    assert executor.calls == []
    assert len(gateway.requests) == 1
    assert result.stats.usage_reported_rounds == 0
    assert result.stats.known_usage is None


@pytest.mark.asyncio
async def test_run_keeps_missing_usage_behavior_without_token_budget():
    gateway = FakeGateway(
        make_call_response("c1").model_copy(update={"usage": None}),
        make_text_response("完成").model_copy(update={"usage": None}),
    )
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    result = await runtime.run(make_request(), context=TEST_CONTEXT)

    assert result.status == AgentRunStatus.COMPLETED
    assert [call.call_id for call in executor.calls] == ["c1"]
    assert result.stats.known_usage is None
    assert result.stats.usage_reported_rounds == 0
