"""从 test_runtime.py 拆分的测试：共享夹具见 _test_runtime_harness.py。"""

from tests.agent._test_runtime_harness import *  # noqa: F401,F403
from app.agent.protocol import LLMMessage


def test_llm_message_requires_explicit_role():
    with pytest.raises(ValidationError):
        LLMMessage(content="缺少角色")

    assert LLMMessage(role="assistant", content="回答").role == "assistant"
    assert LLMMessage(role="user", content="提问").role == "user"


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
