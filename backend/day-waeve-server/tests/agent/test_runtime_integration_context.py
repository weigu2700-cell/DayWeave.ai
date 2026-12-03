"""从 test_runtime_integration.py 拆分的测试：共享夹具见 _test_runtime_integration_harness.py。"""

from tests.agent._test_runtime_integration_harness import *  # noqa: F401,F403


@pytest.mark.parametrize(
    ("policy_overrides", "initial_items", "reason", "rounds", "completed_tools"),
    [
        pytest.param({"max_round_count": 1}, 0, AgentStopReason.ROUND_BUDGET_EXHAUSTED, 1, 0, id="round"),
        pytest.param({"max_history_items": 1}, 2, AgentStopReason.CONTEXT_CAPACITY_EXCEEDED, 0, 0, id="initial_history"),
        pytest.param({"max_history_items": 1}, 0, AgentStopReason.CONTEXT_CAPACITY_EXCEEDED, 1, 1, id="growing_history"),
    ],
)
async def test_run_executes_with_constructed_policy(
    monkeypatch, policy_overrides, initial_items, reason, rounds, completed_tools,
):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("tools", call("estimate", 20), tokens=usage(4, 1)))
    policies = []

    def build_policy(**kwargs):
        policy = BudgetPolicy(**(kwargs | policy_overrides))
        policies.append(policy)
        return policy

    monkeypatch.setattr(runtime_module, "BudgetPolicy", build_policy)
    request = tools.request(
        history=[LLMReplayItem(payload={"type": "message", "id": f"seed-{i}"}) for i in range(initial_items)],
    )
    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT, max_rounds=3, max_history_items=10)

    assert len(policies) == 1
    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == reason
    assert len(gateway.requests) == rounds
    assert tools.calls == [20] * completed_tools
    assert_stats(result, rounds, completed_tools, rounds, usage(4, 1) if rounds else None)

@pytest.mark.parametrize(
    ("max_rounds", "max_tool_calls", "reason"),
    [
        pytest.param(2, 1, AgentStopReason.ROUND_BUDGET_EXHAUSTED, id="round_before_tool_and_token"),
        pytest.param(3, 1, AgentStopReason.TOOL_CALL_BUDGET_EXCEEDED, id="tool_before_token"),
        pytest.param(3, 2, AgentStopReason.TOKEN_BUDGET_EXCEEDED, id="token_when_tool_fits"),
    ],
)
async def test_budget_precedence_preserves_completed_rounds(max_rounds, max_tool_calls, reason):
    tools = ToolHarness()
    first_call = call("first", 15)
    gateway = FakeGateway(
        model_response("first", first_call, tokens=usage(4, 1)),
        model_response("second", call("must_not_execute", 30), tokens=usage(4, 1)),
    )

    result = await tools.runtime(gateway).run(
        tools.request(), context=TEST_CONTEXT, max_rounds=max_rounds, max_tool_calls=max_tool_calls, max_total_tokens=10,
    )

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == reason
    assert result.final_response is None
    assert tools.calls == [15]
    assert len(gateway.requests) == 2
    assert gateway.requests[1].history == [first_call, success("first", 15)]
    assert_stats(result, 2, 1, 2, usage(8, 2))

async def test_concurrent_runs_isolate_budget_deadlines_and_completed_work(monkeypatch):
    tools = ToolHarness()
    real_time = asyncio.get_running_loop().time
    clock = RunClock(monkeypatch)
    start = clock.now
    # Keep the watchdog advancing even if a regression prevents reaching the barrier.
    monkeypatch.setattr(asyncio.get_running_loop(), "time", lambda: clock.now + (real_time() - start))
    waiting_for_final = asyncio.Barrier(2)
    time_advanced = asyncio.Event()
    requests: dict[str, list[LLMRequest]] = {"short": [], "long": []}
    calls = {"short": call("shared", 15), "long": call("shared", 45)}
    seeds = {key: LLMReplayItem(payload={"type": "message", "id": key}) for key in requests}
    final = model_response("long-final", text="预计 45 分钟", tokens=usage(7, 2))

    class ConcurrentGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            key = request.input_text
            requests[key].append(request.model_copy(deep=True))
            if len(requests[key]) == 1:
                tokens = usage(4, 1) if key == "short" else usage(7, 1)
                return model_response(key, calls[key], tokens=tokens)

            await waiting_for_final.wait()
            if key == "short":
                time_advanced.set()
                await clock.advance(2)
                pytest.fail("Short run should be cancelled at its deadline")

            await time_advanced.wait()
            return final

    runtime = tools.runtime(ConcurrentGateway())
    short_request, long_request = (
        LLMRequest(input_text=key, tools=tools.register.list_definitions(), history=[seeds[key]])
        for key in requests
    )
    short, long = await asyncio.wait_for(
        asyncio.gather(
            runtime.run(short_request, context=TEST_CONTEXT, max_rounds=3, max_total_tokens=6, max_run_seconds=1),
            runtime.run(long_request, context=TEST_CONTEXT, max_rounds=2, max_total_tokens=16, max_run_seconds=10),
        ),
        timeout=5,
    )

    assert short.status == AgentRunStatus.STOPPED
    assert short.stop_reason == AgentStopReason.RUN_TIMEOUT
    assert short.final_response is None
    assert_stats(short, 1, 1, 1, usage(4, 1))

    assert long.status == AgentRunStatus.COMPLETED
    assert long.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert long.final_response == final
    assert_stats(long, 2, 1, 2, usage(14, 3))
    assert short.stats is not long.stats

    for key, original, minutes in [("short", short_request, 15), ("long", long_request, 45)]:
        assert len(requests[key]) == 2
        assert original.history == [seeds[key]]
        assert requests[key][0].history == [seeds[key]]
        assert requests[key][1].history == [seeds[key], calls[key], success("shared", minutes)]
    assert requests["short"][1].tool_choice == "auto"
    assert requests["long"][1].tool_choice == "none"
    assert sorted(tools.calls) == [15, 45]

async def test_tools_share_trusted_context_without_adding_it_to_model_protocol():
    tools = ToolHarness()
    received: list[tuple[int, ExecutionContext]] = []

    async def record_context(minutes: int, *, context: ExecutionContext) -> dict[str, int]:
        received.append((minutes, context))
        return {"estimated_minutes": minutes}

    tools.add_tool("check_context", record_context)
    first = call("first", 15, name="check_context")
    second = call("second", 30, name="check_context")
    final = model_response("final", text="完成")
    gateway = FakeGateway(model_response("r1", first), model_response("r2", second), final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_tool_seconds=1)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.final_response == final
    assert_stats(result, 3, 2, 0)
    assert [minutes for minutes, _ in received] == [15, 30]
    assert all(context is TEST_CONTEXT and context.user_id == TEST_CONTEXT.user_id for _, context in received)
    assert [request.history for request in gateway.requests] == [
        [],
        [first, success("first", 15)],
        [first, success("first", 15), second, success("second", 30)],
    ]
    for request in gateway.requests:
        definition = next(tool for tool in request.tools if tool.name == "check_context")
        assert definition.parameters["properties"] == EstimateArgs.model_json_schema()["properties"]
        assert "context" not in request.model_dump()
        assert str(TEST_CONTEXT.user_id) not in request.model_dump_json()

@pytest.mark.parametrize("allow_extra", [False, True], ids=["strict_schema", "allows_extra"])
async def test_model_supplied_context_cannot_override_trusted_context(allow_extra):
    tools = ToolHarness()
    received: list[ExecutionContext] = []

    class ExtraEstimateArgs(BaseModel):
        model_config = ConfigDict(strict=True, extra="allow")
        minutes: int = Field(gt=0)

    async def record_context(minutes: int, *, context: ExecutionContext) -> dict[str, int]:
        received.append(context)
        return {"estimated_minutes": minutes}

    tools.register.register_tool(ToolSpec(
        name="check_context",
        description="估算任务用时",
        args_model=ExtraEstimateArgs if allow_extra else EstimateArgs,
        handler=record_context,
    ))
    forged = call("forged", 15, name="check_context").model_copy(update={
        "arguments": json.dumps({"minutes": 15, "context": {"user_id": "forged-user"}}),
    })
    valid = call("valid", 20, name="check_context")
    final = model_response("final", text="完成")
    gateway = FakeGateway(model_response("r1", forged), model_response("r2", valid), final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.final_response == final
    assert len(received) == 1
    assert received[0] is TEST_CONTEXT
    assert_stats(result, 3, 2, 0)
    rejected = gateway.requests[1].history[1]
    assert isinstance(rejected, LLMToolResult)
    assert rejected.call_id == forged.call_id
    assert json.loads(rejected.output) == {
        "ok": False,
        "error": {"code": "invalid_arguments", "message": "工具参数不符合要求"},
    }
    assert gateway.requests[2].history == [forged, rejected, valid, success("valid", 20)]
    assert str(TEST_CONTEXT.user_id) not in gateway.requests[2].model_dump_json()

@pytest.mark.parametrize("entry_point", ["run", "run_round"])
@pytest.mark.parametrize("invalid_context", [None, {"user_id": TEST_CONTEXT.user_id}], ids=["none", "mapping"])
async def test_runtime_entry_points_reject_invalid_context_before_gateway(entry_point, invalid_context):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("tools", call("must_not_execute")))
    run = getattr(tools.runtime(gateway), entry_point)

    with pytest.raises(TypeError, match="context must be an ExecutionContext"):
        await run(tools.request(), context=invalid_context)

    assert gateway.requests == []
    assert tools.calls == []
