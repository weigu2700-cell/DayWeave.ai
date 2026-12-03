"""从 test_runtime_integration.py 拆分的测试：共享夹具见 _test_runtime_integration_harness.py。"""

from tests.agent._test_runtime_integration_harness import *  # noqa: F401,F403


@pytest.mark.parametrize(
    ("final_usage", "expected_usage", "reported_rounds"),
    [
        pytest.param(usage(4, 1), usage(8, 2), 2, id="exact"),
        pytest.param(usage(8, 2), usage(12, 3), 2, id="overspent"),
        pytest.param(None, usage(4, 1), 1, id="missing_final_usage"),
    ],
)
async def test_token_budget_preserves_final_answer(final_usage, expected_usage, reported_rounds):
    tools = ToolHarness()
    first = call("estimate_before_final", 25)
    final = model_response("final", text="建议预留 25 分钟。", tokens=final_usage)
    gateway = FakeGateway(model_response("first", first, tokens=usage(4, 1)), final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_total_tokens=10)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.final_response == final
    assert len(gateway.requests) == 2
    assert gateway.requests[1].history == [first, success(first.call_id, 25)]
    assert tools.calls == [25]
    assert_stats(result, 2, 1, reported_rounds, expected_usage)

async def test_token_budget_preserves_first_round_final_answer_without_usage():
    tools = ToolHarness()
    final = model_response("final", text="可以先列出三件最重要的事。")
    gateway = FakeGateway(final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_total_tokens=10)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.final_response == final
    assert len(gateway.requests) == 1
    assert tools.calls == []
    assert_stats(result, 1, 0, 0)

@pytest.mark.parametrize(
    ("reported_usage", "reason"),
    [
        pytest.param(usage(8, 2), AgentStopReason.TOKEN_BUDGET_EXCEEDED, id="exact"),
        pytest.param(usage(12, 3), AgentStopReason.TOKEN_BUDGET_EXCEEDED, id="overspent"),
        pytest.param(None, AgentStopReason.TOKEN_USAGE_UNAVAILABLE, id="missing_usage"),
    ],
)
async def test_token_budget_stops_all_tools_in_blocked_batch(reported_usage, reason):
    tools = ToolHarness()
    gateway = FakeGateway(
        model_response("tools", call("first", 15), call("second", 30), tokens=reported_usage),
        model_response("must_not_run", text="完成"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_total_tokens=10)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == reason
    assert result.final_response is None
    assert len(gateway.requests) == 1
    assert tools.calls == []
    assert_stats(result, 1, 0, int(reported_usage is not None), reported_usage)

@pytest.mark.parametrize(
    ("known_usage", "reported_rounds"),
    [
        pytest.param(usage(8, 2), 2, id="exact_budget_before_gateway"),
        pytest.param(usage(12, 3), 1, id="known_overspend_takes_priority_over_missing_usage"),
    ],
)
async def test_token_budget_checks_existing_usage_before_gateway(known_usage, reported_rounds):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("must_not_run", call("forbidden")))
    policy = BudgetPolicy(max_round_count=3, max_call_count=2, max_total_tokens=10)
    stats = AgentRunStats(
        round_count=2, tool_call_count=1, usage_reported_rounds=reported_rounds, known_usage=known_usage,
    )
    original_stats = stats.model_copy(deep=True)

    with pytest.raises(TokenBudgetExceededError):
        await tools.runtime(gateway).run_round(tools.request(), context=TEST_CONTEXT, stats=stats, policy=policy)

    assert gateway.requests == []
    assert tools.calls == []
    assert stats == original_stats
