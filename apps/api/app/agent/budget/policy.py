from pydantic import BaseModel, ConfigDict, Field

from app.agent.budget.errors import (
    TokenBudgetExceededError,
    TokenUsageUnavailableError,
    ToolCallBudgetExceededError,
)


DEFAULT_MAX_ROUNDS = 8
DEFAULT_MAX_HISTORY_ITEMS = 128
DEFAULT_MAX_TOOL_CALLS = 16


class BudgetPolicy(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
    )

    max_round_count: int = Field(default=DEFAULT_MAX_ROUNDS, gt=0)
    max_history_items: int = Field(default=DEFAULT_MAX_HISTORY_ITEMS, gt=0)
    max_call_count: int = Field(default=DEFAULT_MAX_TOOL_CALLS, ge=0)

    max_total_tokens: int | None = Field(
        default=None,
        gt=0,
    )

    max_run_seconds: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )
    max_tool_seconds: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    def ensure_tool_capacity(
            self,
            *,
            used: int,
            requested: int
    ) -> None:

        remaining = self.max_call_count - used

        if remaining < 0 or remaining < requested:
            raise ToolCallBudgetExceededError(
                "工具调用次数不足"
            )

    def ensure_total_tokens(
            self,
            *,
            used: int,
            usage_complete: bool
    ) -> None:

        if self.max_total_tokens is None:
            return

        if used >= self.max_total_tokens:
            raise TokenBudgetExceededError(
                "Token额度已达上限"
            )

        if not usage_complete:
            raise TokenUsageUnavailableError(
                "Token 消耗统计不完整，无法确认剩余预算"
            )
