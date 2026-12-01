import pytest

from app.agent.context.execution_context import ExecutionContext
from app.agent.context.errors import ContextIntegrityError
from app.agent.context.history import ContextHistory
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.agent.protocol import (
    LLMFunctionCall,
    LLMRequest,
    LLMResponse,
    LLMReplayItem,
    LLMToolDefinition,
    LLMToolResult,
)
from tests.agent._execution_context import TEST_CONTEXT


def call(call_id: str) -> LLMFunctionCall:
    return LLMFunctionCall(call_id=call_id, name="f", arguments="{}")


def result(call_id: str) -> LLMToolResult:
    return LLMToolResult(call_id=call_id, output=f"out:{call_id}")


def replay() -> LLMReplayItem:
    return LLMReplayItem(payload={"type": "message"})


def response(*items: LLMFunctionCall | LLMReplayItem) -> LLMResponse:
    return LLMResponse(
        response_id="resp",
        model="test-model",
        status="completed",
        text="",
        output_items=list(items),
    )


class FakeGateway:
    def __init__(self, *responses: LLMResponse) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        return self._responses.pop(0)


class FakeExecutor:
    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        return result(call.call_id)


def make_request(history: list | None = None) -> LLMRequest:
    return LLMRequest(
        input_text="继续",
        tools=[LLMToolDefinition(name="f", description="测试工具", parameters={})],
        history=history if history is not None else [],
    )


# ---------------------------------------------------------------------------
# 初始历史校验
# ---------------------------------------------------------------------------


def test_invalid_initial_history_is_rejected():
    with pytest.raises(ContextIntegrityError):
        ContextHistory([result("orphan")])


@pytest.mark.asyncio
async def test_run_rejects_invalid_initial_history_before_gateway():
    gateway = FakeGateway()
    runtime = AgentRuntime(gateway, FakeExecutor())

    agent_result = await runtime.run(make_request([result("orphan")]), context=TEST_CONTEXT)

    assert agent_result.status == AgentRunStatus.FAILED
    assert agent_result.stop_reason == AgentStopReason.CONTEXT_INTEGRITY_ERROR
    assert gateway.requests == []


# ---------------------------------------------------------------------------
# 列表所有权隔离
# ---------------------------------------------------------------------------


def test_external_list_mutations_do_not_affect_internal_history():
    source = [call("c1"), result("c1")]
    context = ContextHistory(source)

    source.append(result("extra"))
    source.clear()

    assert context.snapshot() == [call("c1"), result("c1")]


def test_snapshot_returns_a_detached_list():
    context = ContextHistory([call("c1"), result("c1")])

    snapshot = context.snapshot()
    snapshot.append(call("c2"))

    assert context.snapshot() == [call("c1"), result("c1")]


# ---------------------------------------------------------------------------
# 正确结果配对
# ---------------------------------------------------------------------------


def test_merge_pairs_results_by_call_id_regardless_of_order():
    merged = ContextHistory.merge_round_history(
        response(replay(), call("c1"), replay(), call("c2")),
        [result("c2"), result("c1")],
    )

    assert [getattr(item, "call_id", None) for item in merged] == [
        None, "c1", "c1", None, "c2", "c2",
    ]
    assert merged[2].output == "out:c1"
    assert merged[5].output == "out:c2"


# ---------------------------------------------------------------------------
# 缺失结果检查 / 多余结果检查
# ---------------------------------------------------------------------------


def test_append_round_rejects_missing_result():
    context = ContextHistory([call("c1"), result("c1")])
    before = context.snapshot()

    with pytest.raises(ContextIntegrityError, match="缺少对应工具结果"):
        context.append_round(response(call("c2")), [])

    assert context.snapshot() == before


def test_append_round_rejects_extra_result():
    context = ContextHistory([])

    with pytest.raises(ContextIntegrityError, match="没有对应调用"):
        context.append_round(response(replay()), [result("orphan")])


# ---------------------------------------------------------------------------
# 重复 ID 检查
# ---------------------------------------------------------------------------


def test_duplicate_call_ids_in_response_are_rejected():
    with pytest.raises(ContextIntegrityError, match="重复的工具调用 ID"):
        ContextHistory.merge_round_history(
            response(call("c1"), call("c1")),
            [result("c1"), result("c1")],
        )


def test_duplicate_result_ids_are_rejected():
    with pytest.raises(ContextIntegrityError, match="重复的调用 ID"):
        ContextHistory.merge_round_history(
            response(call("c1")),
            [result("c1"), result("c1")],
        )


# ---------------------------------------------------------------------------
# 原子更新 / 跨轮历史完整性
# ---------------------------------------------------------------------------


def test_failed_candidate_validation_leaves_history_unchanged():
    initial = [call("c1"), result("c1")]
    context = ContextHistory(initial)

    # 合并本身合法（c1 有结果），但候选历史与已有 c1 冲突。
    with pytest.raises(ContextIntegrityError):
        context.append_round(response(call("c1")), [result("c1")])

    assert context.snapshot() == initial


def test_call_id_conflicting_with_history_is_rejected():
    context = ContextHistory([call("c1"), result("c1")])

    with pytest.raises(ContextIntegrityError):
        context.append_round(response(call("c1")), [result("c1")])

    context.append_round(response(call("c2")), [result("c2")])
    assert [getattr(item, "call_id", None) for item in context.snapshot()] == [
        "c1", "c1", "c2", "c2",
    ]


# ---------------------------------------------------------------------------
# Runtime 职责抽离
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_runtime_delegates_history_to_context_history(monkeypatch):
    observed: list[tuple] = []
    original_append_round = ContextHistory.append_round

    def spy(self, round_response, tool_results):
        observed.append((round_response, tool_results))
        return original_append_round(self, round_response, tool_results)

    monkeypatch.setattr(ContextHistory, "append_round", spy)

    gateway = FakeGateway(response(call("c2")), response(replay()))
    runtime = AgentRuntime(gateway, FakeExecutor())
    request = make_request([call("c1"), result("c1")])

    agent_result = await runtime.run(request, context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.COMPLETED
    assert len(observed) == 1
    assert gateway.requests[0].history == [call("c1"), result("c1")]
    assert gateway.requests[1].history == [
        call("c1"), result("c1"), call("c2"), result("c2"),
    ]
    assert request.history == [call("c1"), result("c1")]


class WrongCallIdExecutor:
    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        return result("unexpected")


# ---------------------------------------------------------------------------
# 职责抽离 / 异常边界 / 错误分类 / 执行前保护
# ---------------------------------------------------------------------------


def test_legacy_merge_method_is_removed_from_runtime():
    assert not hasattr(AgentRuntime, "merge_round_history")


def test_snapshot_returns_a_fresh_list_each_time():
    context = ContextHistory([call("c1"), result("c1")])

    first = context.snapshot()
    second = context.snapshot()

    assert first is not second


@pytest.mark.asyncio
async def test_each_round_receives_an_independent_history_list():
    gateway = FakeGateway(response(call("c1")), response(replay()))
    runtime = AgentRuntime(gateway, FakeExecutor())

    agent_result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.COMPLETED
    assert len(gateway.requests) == 2
    assert gateway.requests[0].history is not gateway.requests[1].history


@pytest.mark.asyncio
async def test_context_error_from_round_update_is_classified():
    gateway = FakeGateway(response(call("c1")))
    runtime = AgentRuntime(gateway, WrongCallIdExecutor())

    agent_result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.FAILED
    assert agent_result.stop_reason == AgentStopReason.CONTEXT_INTEGRITY_ERROR
    assert agent_result.final_response is None
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_unlisted_tool_is_still_rejected_before_execution():
    rejected = LLMResponse(
        response_id="resp_unlisted",
        model="test-model",
        status="completed",
        text="",
        output_items=[
            LLMFunctionCall(call_id="c1", name="unlisted", arguments="{}")
        ],
    )
    gateway = FakeGateway(rejected)
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    agent_result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.FAILED
    assert agent_result.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert agent_result.rejected_response is not None
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_duplicate_call_ids_in_one_response_are_rejected_before_execution():
    gateway = FakeGateway(response(call("c1"), call("c1")))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)

    agent_result = await runtime.run(make_request(), context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.FAILED
    assert agent_result.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert agent_result.rejected_response is not None
    assert len(gateway.requests) == 1


@pytest.mark.asyncio
async def test_call_id_reused_from_history_is_rejected_before_execution():
    gateway = FakeGateway(response(call("c1")))
    executor = FakeExecutor()
    runtime = AgentRuntime(gateway, executor)
    request = make_request([call("c1"), result("c1")])

    agent_result = await runtime.run(request, context=TEST_CONTEXT, max_rounds=2)

    assert agent_result.status == AgentRunStatus.FAILED
    assert agent_result.stop_reason == AgentStopReason.INTERNAL_ERROR
    assert agent_result.rejected_response is not None
    assert len(gateway.requests) == 1
