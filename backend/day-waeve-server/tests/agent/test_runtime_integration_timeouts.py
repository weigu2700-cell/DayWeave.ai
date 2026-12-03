"""从 test_runtime_integration.py 拆分的测试：共享夹具见 _test_runtime_integration_harness.py。"""

from tests.agent._test_runtime_integration_harness import *  # noqa: F401,F403


@pytest.mark.parametrize("max_run_seconds", [None, 2, 0.25], ids=["unlimited", "integer_budget", "fractional_budget"])
async def test_run_completes_within_time_budget(monkeypatch, max_run_seconds):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    invocation = call("estimate", 20)
    final = model_response("final", text="预计 20 分钟", tokens=usage(7, 2))

    class DelayedGateway(FakeGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            await clock.advance(0.1)
            return await super().generate(request)

    gateway = DelayedGateway(model_response("first", invocation, tokens=usage(5, 1)), final)
    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=max_run_seconds)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.final_response == final
    assert len(gateway.requests) == 2
    assert gateway.requests[1].history == [invocation, success(invocation.call_id, 20)]
    assert tools.calls == [20]
    assert_stats(result, 2, 1, 2, usage(12, 3))

async def test_time_budget_expiring_during_gateway_wait_stops_the_run(monkeypatch):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    cancelled = asyncio.Event()

    class SlowGateway(FakeGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            response = await super().generate(request)
            try:
                await clock.advance(2)
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return response

    gateway = SlowGateway(
        model_response("late", call("must_not_execute"), tokens=usage(50, 5)),
        model_response("must_not_request", text="完成"),
    )
    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=1)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.RUN_TIMEOUT
    assert result.final_response is None
    assert len(gateway.requests) == 1
    assert cancelled.is_set()
    assert tools.calls == []
    assert_stats(result, 0, 0, 0)

@pytest.mark.parametrize("prior_tool_finished", [False, True], ids=["first_tool", "after_completed_tool"])
async def test_time_budget_expiring_during_tool_wait_preserves_completed_work(monkeypatch, prior_tool_finished):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    slow_calls = []
    cancelled = asyncio.Event()

    async def slow_tool(minutes: int, *, context: ExecutionContext):
        slow_calls.append(minutes)
        try:
            await clock.advance(2)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return {"estimated_minutes": minutes}

    tools.add_tool("slow", slow_tool)
    batch = [call("completed", 10)] if prior_tool_finished else []
    batch.extend([call("in_flight", 20, name="slow"), call("must_not_execute", 30)])
    gateway = FakeGateway(
        model_response("tools", *batch, tokens=usage(8, 3)),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=1)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.RUN_TIMEOUT
    assert result.final_response is None
    assert len(gateway.requests) == 1
    assert slow_calls == [20]
    assert cancelled.is_set()
    assert tools.calls == ([10] if prior_tool_finished else [])
    assert_stats(result, 1, int(prior_tool_finished), 1, usage(8, 3))

async def test_time_budget_is_shared_across_rounds(monkeypatch):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    first = call("finished", 15, name="timed")
    requests = []

    async def timed_tool(minutes: int, *, context: ExecutionContext):
        await clock.advance(0.25)
        return await tools.estimate(minutes, context=context)

    tools.add_tool("timed", timed_tool)

    class TimedGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            requests.append(request)
            match len(requests):
                case 1:
                    await clock.advance(0.5)
                    return model_response("r1", first, tokens=usage(8, 2))
                case 2:
                    await clock.advance(0.5)
                    return model_response("late", call("unreachable", 30), tokens=usage(5, 2))
                case _:
                    return model_response("must_not_request", text="完成")

    result = await tools.runtime(TimedGateway()).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=1)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.RUN_TIMEOUT
    assert len(requests) == 2
    assert requests[1].history == [first, success(first.call_id, 15)]
    assert tools.calls == [15]
    assert_stats(result, 1, 1, 1, usage(8, 2))

@pytest.mark.parametrize("source", ["gateway", "tool"])
async def test_inner_timeout_error_is_not_a_run_timeout(source):
    tools = ToolHarness()

    class InternallyTimedOutGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            raise TimeoutError("gateway 自己的超时")

    async def internally_timed_out_tool(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        raise TimeoutError("handler 自己的超时")

    tools.add_tool("internally_timed_out", internally_timed_out_tool)
    gateway = (
        InternallyTimedOutGateway()
        if source == "gateway"
        else FakeGateway(model_response("tools", call("inner_timeout", 15, name="internally_timed_out"), tokens=usage(5, 1)))
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=60)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert tools.calls == ([] if source == "gateway" else [15])
    if source == "gateway":
        assert_stats(result, 0, 0, 0)
    else:
        assert_stats(result, 1, 0, 1, usage(5, 1))

async def test_external_cancellation_propagates_with_time_budget_enabled():
    tools = ToolHarness()
    started = asyncio.Event()
    cancelled = asyncio.Event()

    class WaitingGateway(LLMGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            pytest.fail("被取消的模型请求不应返回结果")

    running = asyncio.create_task(tools.runtime(WaitingGateway()).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=60))
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert running.cancelled()
        assert cancelled.is_set()
        assert tools.calls == []
    finally:
        if not running.done():
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)

@pytest.mark.parametrize(
    "max_run_seconds",
    [
        pytest.param(0, id="zero"),
        pytest.param(-1, id="negative_integer"),
        pytest.param(-0.5, id="negative_float"),
        pytest.param(True, id="true"),
        pytest.param(False, id="false"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(float("inf"), id="positive_infinity"),
        pytest.param(float("-inf"), id="negative_infinity"),
        pytest.param("1", id="numeric_string"),
    ],
)
async def test_invalid_time_budget_is_rejected_before_gateway(max_run_seconds):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("must_not_run", call("forbidden")))

    with pytest.raises(ValueError, match="时间总预算"):
        await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=max_run_seconds)

    assert gateway.requests == []
    assert tools.calls == []

@pytest.mark.parametrize("tool_budget", [None, 1.0], ids=["disabled", "independent_per_tool"])
async def test_tool_time_budget_allows_each_tool_to_finish(monkeypatch, tool_budget):
    clock = RunClock(monkeypatch)
    tools = ToolHarness()

    async def timed_estimate(minutes: int, *, context: ExecutionContext):
        await clock.advance(0.75)
        return await tools.estimate(minutes, context=context)

    tools.add_tool("timed", timed_estimate)
    first = call("first", 15, name="timed")
    second = call("second", 35, name="timed")
    final = model_response("final", text="共需 50 分钟", tokens=usage(9, 2))
    gateway = FakeGateway(model_response("tools", first, second, tokens=usage(5, 1)), final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_tool_seconds=tool_budget)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.final_response == final
    assert len(gateway.requests) == 2
    assert gateway.requests[1].history == [first, success("first", 15), second, success("second", 35)]
    assert tools.calls == [15, 35]
    assert_stats(result, 2, 2, 2, usage(14, 3))

@pytest.mark.parametrize(
    ("run_budget", "elapsed", "stop_reason"),
    [
        pytest.param(5, 1.25, AgentStopReason.TOOL_TIMEOUT, id="tool_deadline_first"),
        pytest.param(0.5, 0.75, AgentStopReason.RUN_TIMEOUT, id="run_deadline_first"),
        pytest.param(0.5, 1.25, AgentStopReason.RUN_TIMEOUT, id="both_due_run_deadline_first"),
    ],
)
async def test_tool_and_run_timeouts_report_the_first_deadline(monkeypatch, run_budget, elapsed, stop_reason):
    clock = RunClock(monkeypatch)
    tools = ToolHarness()
    cancelled = asyncio.Event()
    attempts = []

    async def slow_tool(minutes: int, *, context: ExecutionContext):
        attempts.append(minutes)
        try:
            await clock.advance(elapsed)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return {"estimated_minutes": minutes}

    tools.add_tool("slow", slow_tool)
    gateway = FakeGateway(
        model_response("tools", call("slow", 20, name="slow"), tokens=usage(8, 3)),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(
        tools.request(), context=TEST_CONTEXT, max_run_seconds=run_budget, max_tool_seconds=1,
    )

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == stop_reason
    assert result.final_response is None
    assert len(gateway.requests) == 1
    assert attempts == [20]
    assert cancelled.is_set()
    assert_stats(result, 1, 0, 1, usage(8, 3))

async def test_tool_time_budget_preserves_completed_count_and_does_not_retry(monkeypatch):
    clock = RunClock(monkeypatch)
    tools = ToolHarness()
    attempts = []
    committed_effects = []

    async def commit_then_wait(minutes: int, *, context: ExecutionContext):
        attempts.append(minutes)
        committed_effects.append(f"提交 {minutes}")
        await clock.advance(2)
        return {"estimated_minutes": minutes}

    tools.add_tool("commit_then_wait", commit_then_wait)
    gateway = FakeGateway(
        model_response(
            "tools",
            call("completed", 10),
            call("timed_out", 20, name="commit_then_wait"),
            call("must_not_execute", 30),
            tokens=usage(10, 4),
        ),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_tool_seconds=1)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.TOOL_TIMEOUT
    assert result.final_response is None
    assert len(gateway.requests) == 1
    assert tools.calls == [10]
    assert attempts == [20]
    assert committed_effects == ["提交 20"]
    assert_stats(result, 1, 1, 1, usage(10, 4))

async def test_tool_internal_timeout_is_not_misclassified_as_budget_expiry():
    tools = ToolHarness()

    async def internal_timeout(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        raise TimeoutError("下游操作自身的超时")

    tools.add_tool("internal_timeout", internal_timeout)
    gateway = FakeGateway(
        model_response("tools", call("inner", 20, name="internal_timeout"), tokens=usage(6, 2)),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=60, max_tool_seconds=30)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert len(gateway.requests) == 1
    assert tools.calls == [20]
    assert_stats(result, 1, 0, 1, usage(6, 2))

async def test_external_cancellation_propagates_through_tool_time_budget():
    tools = ToolHarness()
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def wait_for_cancel(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        started.set()
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        pytest.fail("被取消的工具不应返回结果")

    tools.add_tool("wait_for_cancel", wait_for_cancel)
    gateway = FakeGateway(model_response("tools", call("running", 20, name="wait_for_cancel"), call("remaining", 30)))
    task = asyncio.create_task(
        tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=60, max_tool_seconds=30)
    )
    try:
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert cancelled.is_set()
        assert tools.calls == [20]
        assert len(gateway.requests) == 1
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

@pytest.mark.parametrize(
    "tool_budget",
    [
        pytest.param(0, id="zero"),
        pytest.param(-0.5, id="negative"),
        pytest.param(True, id="true"),
        pytest.param(False, id="false"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(float("inf"), id="positive_infinity"),
        pytest.param(float("-inf"), id="negative_infinity"),
        pytest.param("1", id="numeric_string"),
    ],
)
async def test_invalid_tool_time_budget_is_rejected_before_gateway(tool_budget):
    tools = ToolHarness()
    gateway = FakeGateway(model_response("must_not_run", call("forbidden")))

    with pytest.raises(ValueError, match="max_tool_seconds"):
        await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_tool_seconds=tool_budget)

    assert gateway.requests == []
    assert tools.calls == []

@pytest.mark.parametrize(
    ("max_run_seconds", "stop_reason", "completed_tools"),
    [
        pytest.param(None, AgentStopReason.TOOL_TIMEOUT, 1, id="tool_deadline"),
        pytest.param(0.5, AgentStopReason.RUN_TIMEOUT, 2, id="run_deadline"),
    ],
)
async def test_late_tool_result_after_cancellation_does_not_resume_run(
    monkeypatch, max_run_seconds, stop_reason, completed_tools,
):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    cancelled = asyncio.Event()

    async def return_after_cancel(minutes: int, *, context: ExecutionContext):
        tools.calls.append(minutes)
        try:
            await clock.advance(1.5 if max_run_seconds is None else 0.75)
        except asyncio.CancelledError:
            cancelled.set()
        return {"estimated_minutes": minutes}

    tools.add_tool("late", return_after_cancel)
    gateway = FakeGateway(
        model_response(
            "tools",
            call("completed", 10),
            call("late", 20, name="late"),
            call("must_not_execute", 30),
            tokens=usage(8, 2),
        ),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(
        tools.request(), context=TEST_CONTEXT, max_run_seconds=max_run_seconds, max_tool_seconds=1,
    )

    assert cancelled.is_set()
    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == stop_reason
    assert result.final_response is None
    assert tools.calls == [10, 20]
    assert len(gateway.requests) == 1
    assert_stats(result, 1, completed_tools, 1, usage(8, 2))

async def test_late_gateway_response_after_cancellation_is_not_executed(monkeypatch):
    tools = ToolHarness()
    clock = RunClock(monkeypatch)
    cancelled = asyncio.Event()

    class LateGateway(FakeGateway):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            response = await super().generate(request)
            try:
                await clock.advance(2)
            except asyncio.CancelledError:
                cancelled.set()
            return response

    gateway = LateGateway(
        model_response("late", call("must_not_execute", 20), tokens=usage(8, 2)),
        model_response("must_not_request", text="完成"),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_run_seconds=1)

    assert cancelled.is_set()
    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.RUN_TIMEOUT
    assert result.final_response is None
    assert tools.calls == []
    assert len(gateway.requests) == 1
    assert_stats(result, 1, 0, 1, usage(8, 2))
