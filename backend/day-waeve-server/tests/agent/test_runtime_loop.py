"""从 test_runtime.py 拆分的测试：共享夹具见 _test_runtime_harness.py。"""

from tests.agent._test_runtime_harness import *  # noqa: F401,F403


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
