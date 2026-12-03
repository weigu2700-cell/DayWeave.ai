"""从 test_runtime_integration.py 拆分的测试：共享夹具见 _test_runtime_integration_harness.py。"""

from tests.agent._test_runtime_integration_harness import *  # noqa: F401,F403


async def test_gateway_failure_does_not_count_as_a_returned_round():
    tools = ToolHarness()
    first = call("completed", 15)
    gateway = FakeGateway(
        model_response("r1", first, tokens=usage(8, 2)),
        LLMGatewayError(LLMErrorCode.TIMEOUT, "测试超时"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.GATEWAY_ERROR)
    assert len(gateway.requests) == 2
    assert gateway.requests[1].history == [first, success("completed", 15)]
    assert tools.calls == [15]
    assert_stats(result, 1, 1, 1, usage(8, 2))

@pytest.mark.parametrize("error_type", [KeyError, TypeError, RuntimeError])
async def test_handler_failure_is_internal_and_keeps_preceding_tool_count(error_type):
    tools = ToolHarness()
    failed_calls = []

    async def fail(minutes: int, *, context: ExecutionContext):
        failed_calls.append(minutes)
        raise error_type("来自已注册工具的 handler")

    tools.add_tool("fail", fail)
    gateway = FakeGateway(
        model_response("r1", call("success", 15), call("failed", 40, name="fail"), tokens=usage(8, 2))
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert len(gateway.requests) == 1
    assert tools.calls == [15]
    assert failed_calls == [40]
    assert_stats(result, 1, 1, 1, usage(8, 2))

async def test_unserializable_tool_result_is_internal_and_never_replayed():
    tools = ToolHarness()

    async def return_set(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        return {minutes}

    tools.add_tool("return_set", return_set)
    gateway = FakeGateway(model_response("r1", call("bad_json", name="return_set"), tokens=usage(5, 3)))

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert len(gateway.requests) == 1
    assert tools.calls == [25]
    assert_stats(result, 1, 0, 1, usage(5, 3))

@pytest.mark.parametrize("stage", ["gateway", "tool"])
async def test_task_cancellation_propagates_from_gateway_or_tool(stage):
    tools = ToolHarness()
    started = asyncio.Event()

    async def wait_until_cancelled():
        started.set()
        await asyncio.Future()

    class WaitingGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            await wait_until_cancelled()
            pytest.fail("已取消的网关不应生成响应")

    async def waiting_tool(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        await wait_until_cancelled()

    tools.add_tool("wait", waiting_tool)
    gateway = WaitingGateway() if stage == "gateway" else FakeGateway(
        model_response("r1", call("blocked", name="wait"))
    )
    running = asyncio.create_task(tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT))
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert running.cancelled()
        assert tools.calls == ([] if stage == "gateway" else [25])
    finally:
        if not running.done():
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)

async def test_concurrent_runs_on_one_runtime_isolate_identity_history_and_stats():
    tools = ToolHarness()
    handlers_running = asyncio.Barrier(2)
    other_context = ExecutionContext(user_id=UUID("76362fa0-5a4e-4bd5-a32f-a62156fc5ecc"))
    observed_contexts: dict[int, ExecutionContext] = {}

    async def observe_identity(minutes: int, *, context: ExecutionContext) -> dict[str, int]:
        await handlers_running.wait()
        observed_contexts[minutes] = context
        return await tools.estimate(minutes, context=context)

    tools.add_tool("observe_identity", observe_identity)
    requests: dict[str, list[LLMRequest]] = {"A": [], "B": []}
    calls = {"A": call("a", 15, name="observe_identity"), "B": call("b", 45, name="observe_identity")}

    class ConcurrentGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            run_id = request.input_text
            requests[run_id].append(request.model_copy(deep=True))
            if len(requests[run_id]) == 1:
                if run_id == "A":
                    return model_response("a_1", calls["A"], tokens=usage(5, 1))
                return model_response("b_1", calls["B"], tokens=usage(20, 3))
            return model_response(run_id, text=f"回复 {run_id}", tokens=usage(7, 2) if run_id == "A" else None)

    runtime = tools.runtime(ConcurrentGateway())
    a, b = await asyncio.wait_for(
        asyncio.gather(
            runtime.run(LLMRequest(input_text="A", tools=tools.register.list_definitions()), context=TEST_CONTEXT),
            runtime.run(LLMRequest(input_text="B", tools=tools.register.list_definitions()), context=other_context),
        ),
        timeout=2,
    )

    for run_id, result, minutes in [("A", a, 15), ("B", b, 45)]:
        assert result.status == AgentRunStatus.COMPLETED
        assert result.final_response.text == f"回复 {run_id}"
        assert len(requests[run_id]) == 2
        assert requests[run_id][0].history == []
        assert requests[run_id][1].history == [calls[run_id], success(run_id.lower(), minutes)]
    assert sorted(tools.calls) == [15, 45]
    assert observed_contexts[15] is TEST_CONTEXT
    assert observed_contexts[45] is other_context
    assert observed_contexts[15].user_id != observed_contexts[45].user_id
    assert_stats(a, 2, 1, 2, usage(12, 3))
    assert_stats(b, 2, 1, 1, usage(20, 3))
    assert a.stats is not b.stats

@pytest.mark.parametrize(
    "max_rounds",
    [True, False, 1.5, "2", 0, -1],
    ids=["true", "false", "float", "string", "zero", "negative"],
)
async def test_invalid_max_rounds_is_rejected_before_model_or_tool(max_rounds):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("r1", call("would_execute"), tokens=usage(4, 1)))

    with pytest.raises(ValueError, match="最大调用轮数必须是正整数"):
        await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_rounds=max_rounds)

    assert gateway.requests == []
    assert tools.calls == []

async def test_tool_choice_none_blocks_an_otherwise_allowed_tool_in_first_round():
    tools = ToolHarness()
    request = tools.request(tool_choice="none")
    rejected = model_response("r1", call("estimate"), tokens=usage(9, 3))
    gateway = FakeGateway(
        rejected,
        model_response("should_not_be_requested", text="完成"),
    )

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT, max_rounds=2)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert result.rejected_response == rejected
    assert gateway.requests == [request]
    assert tools.calls == []
    assert_stats(result, 1, 0, 1, usage(9, 3))

@pytest.mark.parametrize(
    "scenario",
    ["empty_allowlist", "unlisted_tool", "allowed_then_unlisted"],
)
async def test_registered_tool_outside_request_allowlist_never_executes(scenario):
    tools = ToolHarness()
    tools.add_tool("hidden", tools.estimate)
    request = tools.request()
    request.tools = [tool for tool in request.tools if scenario != "empty_allowlist" and tool.name == "estimate"]
    calls = [call("hidden", 45, name="hidden")]
    if scenario == "allowed_then_unlisted":
        calls.insert(0, call("allowed", 15))
    rejected = model_response("r1", *calls, tokens=usage(4, 1))
    gateway = FakeGateway(
        rejected,
        model_response("should_not_be_requested", text="完成"),
    )

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert result.rejected_response == rejected
    assert gateway.requests == [request]
    assert tools.calls == []
    assert_stats(result, 1, 0, 1, usage(4, 1))

@pytest.mark.parametrize("from_original_history", [False, True], ids=["previous_round", "original_history"])
async def test_tool_call_id_cannot_be_reused_from_history(from_original_history):
    tools = ToolHarness()
    original = call("old", 15)
    historical = [original, success("old", 15)]
    request = tools.request(history=historical if from_original_history else [])
    responses = [] if from_original_history else [model_response("r1", original, tokens=usage(3, 1))]
    responses.append(model_response("collision", call("new", 20), call("old", 45), tokens=usage(4, 2)))
    gateway = FakeGateway(*responses)

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert result.rejected_response == responses[-1]
    assert len(gateway.requests) == len(responses)
    assert gateway.requests[-1].history == historical
    assert request.history == (historical if from_original_history else [])
    assert tools.calls == ([] if from_original_history else [15])
    if from_original_history:
        assert_stats(result, 1, 0, 1, usage(4, 2))
    else:
        assert_stats(result, 2, 1, 2, usage(7, 3))
