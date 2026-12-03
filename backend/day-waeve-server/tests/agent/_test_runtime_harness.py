import inspect
import pytest
from pydantic import ValidationError
from app.agent.context.execution_context import ExecutionContext
from app.agent.budget.policy import BudgetPolicy
from app.agent.budget.errors import ToolCallBudgetExceededError
from app.agent.context.errors import ContextIntegrityError
from app.agent.context.history import ContextHistory
from app.agent.gateway.errors import LLMErrorCode, LLMGatewayError
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import (
    AgentRunResult,
    AgentRunStatus,
    AgentRunStats,
    AgentStopReason,
)
from app.agent.protocol import (
    LLMContextItem,
    LLMFunctionCall,
    LLMRequest,
    LLMResponse,
    LLMReplayItem,
    LLMToolDefinition,
    LLMToolResult,
    TokenUsage,
)
from tests.agent._execution_context import TEST_CONTEXT

class FakeGateway:
    """按预置顺序返回响应，并记录每次收到的请求。"""

    def __init__(self, *responses: LLMResponse) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError("网关收到超出预期的调用")
        return self._responses.pop(0)


class RaisingGateway:
    """每次调用都抛出指定网关错误。"""

    def __init__(self, error: LLMGatewayError) -> None:
        self._error = error
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        raise self._error


class SequenceGateway:
    """先按预置响应返回，最后抛出预置的网关错误。"""

    def __init__(self, *steps: LLMResponse | LLMGatewayError) -> None:
        self._steps = list(steps)
        self.requests: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self._steps:
            raise AssertionError("网关收到超出预期的调用")
        step = self._steps.pop(0)
        if isinstance(step, LLMGatewayError):
            raise step
        return step


class FakeExecutor:
    """记录工具调用，并按 call_id 返回可预测的工具结果。"""

    def __init__(self, outputs: dict[str, str] | None = None) -> None:
        self.calls: list[LLMFunctionCall] = []
        self._outputs = outputs or {}

    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        self.calls.append(call)
        return LLMToolResult(
            call_id=call.call_id,
            output=self._outputs.get(call.call_id, f"ok:{call.call_id}"),
        )


class MismatchedExecutor:
    """返回与 call_id 不匹配的工具结果，用于验证错误不会被吞掉。"""

    async def execute(self, call: LLMFunctionCall, context: ExecutionContext) -> LLMToolResult:
        return LLMToolResult(call_id="unexpected", output="x")


def make_replay(replay_type: str = "message") -> LLMReplayItem:
    return LLMReplayItem(payload={"type": replay_type})


def make_text_response(
        text: str = "完成",
        *,
        status: str | None = "completed",
        response_id: str = "resp_text",
) -> LLMResponse:
    return LLMResponse(
        response_id=response_id,
        model="test-model",
        status=status,
        text=text,
        output_items=[make_replay()],
    )


def make_call_response(
        *call_ids: str,
        response_id: str = "resp_call",
) -> LLMResponse:
    return LLMResponse(
        response_id=response_id,
        model="test-model",
        status="completed",
        text="",
        output_items=[
            LLMFunctionCall(call_id=call_id, name="f", arguments="{}")
            for call_id in call_ids
        ],
    )


def make_mixed_response() -> LLMResponse:
    return LLMResponse(
        response_id="resp_mixed",
        model="test-model",
        status="completed",
        text="",
        output_items=[
            make_replay(),
            LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
            make_replay(),
            LLMFunctionCall(call_id="c2", name="g", arguments="{}"),
        ],
    )


def make_request(
        history: list[LLMContextItem] | None = None,
) -> LLMRequest:
    return LLMRequest(
        input_text="继续",
        tools=[LLMToolDefinition(name=name, description="测试工具", parameters={}) for name in ("f", "g")],
        history=history if history is not None else [],
    )


def make_usage(
        input_tokens: int = 10,
        output_tokens: int = 2,
        total_tokens: int = 12,
) -> TokenUsage:
    return TokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )

