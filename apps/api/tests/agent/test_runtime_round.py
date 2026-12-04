"""从 test_runtime.py 拆分的测试：共享夹具见 _test_runtime_harness.py。"""

from tests.agent._test_runtime_harness import *  # noqa: F401,F403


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
