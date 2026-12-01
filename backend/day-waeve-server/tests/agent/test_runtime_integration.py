import asyncio
import json
from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest
from pydantic import BaseModel, ConfigDict, Field

from app.agent.context.execution_context import ExecutionContext
from app.agent.budget.policy import BudgetPolicy
from app.agent.budget.errors import TokenBudgetExceededError
from app.agent.context.history import ContextHistory
from app.agent.gateway.protocol import LLMGateway
from app.agent.gateway.errors import LLMErrorCode, LLMGatewayError
from app.agent.runtime import runtime as runtime_module
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import AgentRunResult, AgentRunStats, AgentRunStatus, AgentStopReason
from app.agent.protocol import (
    LLMFunctionCall,
    LLMReplayItem,
    LLMRequest,
    LLMResponse,
    LLMToolDefinition,
    LLMToolResult,
    TokenUsage,
)
from app.agent.tools.errors import ToolErrorCode
from app.agent.tools.executor import ToolExecutor
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.spec import ToolSpec
from tests.agent._execution_context import TEST_CONTEXT

pytestmark = pytest.mark.asyncio


class FakeGateway(LLMGateway):
    """Return scripted DTOs and capture the request seen at each gateway boundary."""

    def __init__(self, *steps: LLMResponse | LLMGatewayError):
        self.steps = iter(steps)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request.model_copy(deep=True))
        step = next(self.steps)
        if isinstance(step, LLMGatewayError):
            raise step
        return step


class EstimateArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    minutes: int = Field(gt=0)


class ToolHarness:
    def __init__(self):
        self.register = ToolRegistry()
        self.calls: list[int] = []
        self.add_tool("estimate", self.estimate)

    def add_tool(self, name: str, handler: Callable[..., Awaitable[object]]) -> None:
        self.register.register_tool(
            ToolSpec(name=name, description="估算任务用时", args_model=EstimateArgs, handler=handler)
        )

    async def estimate(self, minutes: int, *, context: ExecutionContext) -> dict[str, int]:
        self.calls.append(minutes)
        return {"estimated_minutes": minutes}

    def request(self, **kwargs) -> LLMRequest:
        return LLMRequest(input_text="安排我的任务", tools=self.register.list_definitions(), **kwargs)

    def runtime(self, gateway: LLMGateway) -> AgentRuntime:
        return AgentRuntime(gateway, ToolExecutor(self.register))


def call(call_id: str, minutes: int = 25, *, name: str = "estimate") -> LLMFunctionCall:
    return LLMFunctionCall(call_id=call_id, name=name, arguments=json.dumps({"minutes": minutes}))


def usage(input_tokens: int, output_tokens: int) -> TokenUsage:
    return TokenUsage(
        input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=input_tokens + output_tokens
    )


def model_response(
    response_id: str,
    *items: LLMFunctionCall | LLMReplayItem,
    text: str = "",
    status: str = "completed",
    tokens: TokenUsage | None = None,
) -> LLMResponse:
    return LLMResponse(
        response_id=response_id, model="fake-model", status=status, text=text, usage=tokens, output_items=list(items)
    )


def success(call_id: str, minutes: int) -> LLMToolResult:
    return LLMToolResult(
        call_id=call_id, output=json.dumps({"ok": True, "data": {"estimated_minutes": minutes}})
    )


def assert_stats(
    result: AgentRunResult, rounds: int, tools: int, reported: int, tokens: TokenUsage | None = None
) -> None:
    assert result.stats == AgentRunStats(
        round_count=rounds, tool_call_count=tools, usage_reported_rounds=reported, known_usage=tokens
    )


def assert_failed(result: AgentRunResult, reason: AgentStopReason) -> None:
    assert result.status == AgentRunStatus.FAILED
    assert result.stop_reason == reason
    assert result.final_response is None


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


class RunClock:
    """Advance the event loop clock while leaving asyncio's timer behavior intact."""

    def __init__(self, monkeypatch):
        loop = asyncio.get_running_loop()
        self.now = loop.time()
        monkeypatch.setattr(loop, "time", lambda: self.now)

    async def advance(self, seconds: float) -> None:
        self.now += seconds
        # Let the loop deliver any deadline callback and its cancellation.
        await asyncio.sleep(0)
        await asyncio.sleep(0)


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
