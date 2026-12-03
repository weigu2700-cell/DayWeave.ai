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

