from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.agent.protocol import LLMResponse, TokenUsage


class AgentRunStatus(StrEnum):
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED = "failed"


class AgentStopReason(StrEnum):
    NO_TOOL_CALLS = "no_tool_calls"
    CONTEXT_CAPACITY_EXCEEDED = "context_capacity_exceeded"
    ROUND_BUDGET_EXHAUSTED = "round_budget_exhausted"
    TOOL_CALL_BUDGET_EXCEEDED = "tool_call_budget_exceeded"
    TOKEN_BUDGET_EXCEEDED = "token_budget_exceeded"

    TOKEN_USAGE_UNAVAILABLE = "token_usage_unavailable"

    MODEL_NOT_COMPLETED = "model_not_completed"
    GATEWAY_ERROR = "gateway_error"
    CONTEXT_INTEGRITY_ERROR = "context_integrity_error"
    INTERNAL_ERROR = "internal_error"
    RUN_TIMEOUT = "run_timeout"
    TOOL_TIMEOUT = "tool_timeout"
    RUN_CANCELLED = "run_cancelled"


class AgentRunStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    round_count: int = Field(ge=0)
    tool_call_count: int = Field(ge=0)

    known_usage: TokenUsage | None = None
    usage_reported_rounds: int = Field(ge=0)


class AgentRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AgentRunStatus
    stop_reason: AgentStopReason
    final_response: LLMResponse | None = None
    rejected_response: LLMResponse | None = Field(
        default=None,
        description="工具调用未通过执行前预校验时被拒绝的模型响应",
    )

    stats: AgentRunStats
