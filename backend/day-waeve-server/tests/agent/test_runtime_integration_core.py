"""从 test_runtime_integration.py 拆分的测试：共享夹具见 _test_runtime_integration_harness.py。"""

from tests.agent._test_runtime_integration_harness import *  # noqa: F401,F403


async def test_first_round_returns_final_text_without_executing_tools():
    tools = ToolHarness()
    final = model_response("final", text="今天适合先完成最紧急的任务。", tokens=usage(12, 8))
    gateway = FakeGateway(final)
    request = tools.request(instructions="用中文回答", max_output_tokens=128)

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT)

    assert result == AgentRunResult(
        status=AgentRunStatus.COMPLETED,
        stop_reason=AgentStopReason.NO_TOOL_CALLS,
        final_response=final,
        stats=AgentRunStats(round_count=1, tool_call_count=0, usage_reported_rounds=1, known_usage=usage(12, 8)),
    )
    assert gateway.requests == [request]
    assert gateway.requests[0].tools[0].parameters["properties"]["minutes"]["exclusiveMinimum"] == 0
    assert tools.calls == []

async def test_single_tool_result_is_sent_before_final_text():
    tools = ToolHarness()
    invocation = call("estimate_one", 35)
    final = model_response("final", text="这件事预计需要 35 分钟。")
    gateway = FakeGateway(model_response("first", invocation), final)

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT, max_rounds=2)

    assert result.status == AgentRunStatus.COMPLETED
    assert result.final_response == final
    assert tools.calls == [35]
    assert gateway.requests[1].history == [invocation, success("estimate_one", 35)]
    assert [request.tool_choice for request in gateway.requests] == ["auto", "none"]
    assert_stats(result, 2, 1, 0)

async def test_multiple_tools_in_one_round_preserve_call_id_and_result_order():
    tools = ToolHarness()
    first, second = call("z_task", 15), call("a_task", 45)
    final = model_response("final", text="两项任务共需 60 分钟。")
    gateway = FakeGateway(model_response("first", first, second), final)

    result = await tools.runtime(gateway).run(tools.request(parallel_tool_calls=True), context=TEST_CONTEXT)

    assert result.final_response == final
    assert tools.calls == [15, 45]
    assert gateway.requests[0].parallel_tool_calls is True
    assert gateway.requests[1].history == [first, success("z_task", 15), second, success("a_task", 45)]
    assert_stats(result, 2, 2, 0)

@pytest.mark.parametrize("has_prior_round", [False, True], ids=["first_round", "after_success"])
async def test_duplicate_call_ids_reject_entire_round_before_any_tool_runs(has_prior_round):
    tools = ToolHarness()
    completed = call("previous_round", 10)
    prior_responses = [model_response("r1", completed, tokens=usage(8, 2))] if has_prior_round else []
    rejected = model_response(
        "duplicate_batch",
        call("unique", 5),
        call("duplicate", 15),
        call("duplicate", 45),
        tokens=usage(12, 4),
    )
    gateway = FakeGateway(*prior_responses, rejected, model_response("should_not_be_requested", text="完成"))

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.INTERNAL_ERROR)
    assert result.rejected_response == rejected
    assert AgentRunResult.model_validate_json(result.model_dump_json()).rejected_response == rejected
    assert len(gateway.requests) == len(prior_responses) + 1
    expected_history = [completed, success("previous_round", 10)] if has_prior_round else []
    assert gateway.requests[-1].history == expected_history
    assert tools.calls == ([10] if has_prior_round else [])
    if has_prior_round:
        assert_stats(result, 2, 1, 2, usage(20, 6))
    else:
        assert_stats(result, 1, 0, 1, usage(12, 4))

async def test_round_history_pairs_reversed_results_by_call_id():
    tools = ToolHarness()
    first, second = call("first", 15), call("second", 30)
    runtime = tools.runtime(FakeGateway(model_response("tools", first, second)))

    response, results = await runtime.run_round(tools.request(), context=TEST_CONTEXT)

    assert ContextHistory.merge_round_history(response, results[::-1]) == [
        first, success("first", 15), second, success("second", 30)
    ]
    assert tools.calls == [15, 30]

async def test_multi_round_replay_preserves_payloads_usage_and_original_request():
    tools = ToolHarness()
    previous = LLMReplayItem(payload={"type": "message", "id": "old", "content": [{"text": "原始上下文"}]})
    reasoning = LLMReplayItem(payload={
        "type": "reasoning", "id": "rs_1", "summary": [{"type": "summary_text", "text": "先估算"}],
        "encrypted_content": "opaque-data",
    })
    message = LLMReplayItem(payload={
        "type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
        "content": [{"type": "output_text", "text": "再安排", "annotations": [{"type": "url_citation"}]}],
    })
    first, second = call("c1", 20), call("c2", 40)
    final = model_response("final", text="已给出时间建议", tokens=usage(30, 7))
    gateway = FakeGateway(
        model_response("r1", reasoning, first, message, tokens=usage(10, 2)),
        model_response("r2", second, tokens=usage(20, 4)),
        final,
    )
    request = tools.request(history=[previous])
    snapshot = request.model_dump(mode="json")
    original_history = request.history

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT, max_rounds=3)

    first_history = [previous, reasoning, first, success("c1", 20), message]
    assert gateway.requests[0].history == [previous]
    assert gateway.requests[1].history == first_history
    assert gateway.requests[2].history == [*first_history, second, success("c2", 40)]
    assert gateway.requests[2].history[1].model_dump() == reasoning.model_dump()
    assert gateway.requests[2].history[4].model_dump() == message.model_dump()
    assert request.history is original_history
    assert request.model_dump(mode="json") == snapshot
    assert result.final_response == final
    assert tools.calls == [20, 40]
    assert_stats(result, 3, 2, 3, usage(60, 13))
    assert AgentRunResult.model_validate_json(result.model_dump_json()) == result

async def test_invalid_arguments_are_replayed_and_model_can_correct_them():
    tools = ToolHarness()
    invalid, corrected = call("invalid", 0), call("corrected", 25)
    final = model_response("final", text="修正为 25 分钟。")
    gateway = FakeGateway(
        model_response("r1", invalid),
        model_response("r2", corrected),
        final,
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    invalid_call, error = gateway.requests[1].history
    assert invalid_call == invalid
    assert isinstance(error, LLMToolResult)
    assert error.call_id == "invalid"
    assert json.loads(error.output) == {
        "ok": False, "error": {"code": ToolErrorCode.INVALID_ARGUMENTS, "message": "工具参数不符合要求"}
    }
    assert gateway.requests[2].history == [invalid, error, corrected, success("corrected", 25)]
    assert tools.calls == [25]
    assert result.final_response == final
    assert_stats(result, 3, 2, 0)

async def test_declared_but_unregistered_tool_is_replayed_as_structured_error():
    tools = ToolHarness()
    missing = call("missing", name="unknown_tool")
    final = model_response("final", text="这个工具当前不可用。", tokens=usage(7, 2))
    gateway = FakeGateway(model_response("r1", missing, tokens=usage(5, 1)), final)

    request = tools.request()
    request.tools.append(
        LLMToolDefinition(name="unknown_tool", description="只在请求中声明的工具", parameters={})
    )
    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT)

    assert len(gateway.requests) == 2
    replayed, error = gateway.requests[1].history
    assert replayed == missing
    assert isinstance(error, LLMToolResult)
    assert error.call_id == "missing"
    assert json.loads(error.output) == {
        "ok": False, "error": {"code": ToolErrorCode.TOOL_NOT_FOUND, "message": "工具未注册"}
    }
    assert tools.calls == []
    assert result.status == AgentRunStatus.COMPLETED
    assert result.final_response == final
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.rejected_response is None
    assert_stats(result, 2, 1, 2, usage(12, 3))

async def test_missing_tool_result_refuses_to_replay_history():
    class WrongCallIdExecutor(ToolExecutor):
        async def execute(self, invocation: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
            result = await super().execute(invocation, context=context)
            return result.model_copy(update={"call_id": "unrelated"})

    tools = ToolHarness()
    gateway = FakeGateway(model_response("r1", call("required"), tokens=usage(4, 2)))
    runtime = AgentRuntime(gateway, WrongCallIdExecutor(tools.register))

    result = await runtime.run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.CONTEXT_INTEGRITY_ERROR)
    assert len(gateway.requests) == 1
    assert tools.calls == [25]
    assert_stats(result, 1, 1, 1, usage(4, 2))

@pytest.mark.parametrize("reported", [False, True], ids=["all_missing", "partially_missing"])
async def test_missing_usage_keeps_unknown_rounds_distinct_from_zero(reported):
    tools = ToolHarness()
    final_usage = usage(0, 0) if reported else None
    gateway = FakeGateway(model_response("r1", call("c1")), model_response("final", text="完成", tokens=final_usage))

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert result.status == AgentRunStatus.COMPLETED
    assert_stats(result, 2, 1, int(reported), final_usage)
    if result.stats.known_usage is not None:
        assert result.stats.known_usage is not result.final_response.usage

async def test_last_round_rejects_tools_even_when_gateway_ignores_tool_choice():
    tools = ToolHarness()
    gateway = FakeGateway(
        model_response("r1", call("allowed", 15), tokens=usage(8, 2)),
        model_response("r2", call("forbidden", 60), tokens=usage(10, 3)),
    )
    request = tools.request()

    result = await tools.runtime(gateway).run(request, context=TEST_CONTEXT, max_rounds=2)

    assert result.status == AgentRunStatus.STOPPED
    assert result.stop_reason == AgentStopReason.ROUND_BUDGET_EXHAUSTED
    assert result.final_response is None
    assert gateway.requests[1].tool_choice == "none"
    assert request.tool_choice == "auto"
    assert tools.calls == [15]
    assert_stats(result, 2, 1, 2, usage(18, 5))

async def test_incomplete_response_counts_usage_but_does_not_execute_its_tools():
    tools = ToolHarness()
    gateway = FakeGateway(
        model_response("r1", call("executed", 15), tokens=usage(8, 2)),
        model_response("r2", call("partial", 60), status="incomplete", tokens=usage(10, 3)),
    )

    result = await tools.runtime(gateway).run(tools.request(), context=TEST_CONTEXT)

    assert_failed(result, AgentStopReason.MODEL_NOT_COMPLETED)
    assert len(gateway.requests) == 2
    assert tools.calls == [15]
    assert_stats(result, 2, 1, 2, usage(18, 5))
