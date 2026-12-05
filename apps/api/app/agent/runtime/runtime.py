import asyncio
import logging

from pydantic import ValidationError

from app.agent.budget.policy import (
    DEFAULT_MAX_HISTORY_ITEMS,
    DEFAULT_MAX_ROUNDS,
    DEFAULT_MAX_TOOL_CALLS,
    BudgetPolicy,
)
from app.agent.budget.errors import (
    TokenBudgetExceededError,
    TokenUsageUnavailableError,
    ToolCallBudgetExceededError,
    ToolExecutionTimeoutError,
)
from app.agent.context.errors import (
    ContextCapacityExceededError,
    ContextIntegrityError,
)
from app.agent.context.history import ContextHistory
from app.agent.context.execution_context import ExecutionContext, require_execution_context
from app.agent.gateway.errors import LLMGatewayError
from app.agent.gateway.protocol import LLMGateway
from app.agent.runtime.errors import (
    AgentModelNotCompletedError,
    AgentRoundBudgetExceededError,
    AgentToolPrevalidationError,
)
from app.agent.runtime.models import AgentRunResult, AgentRunStats, AgentStopReason, AgentRunStatus
from app.agent.protocol import (
    LLMFunctionCall,
    LLMRequest,
    LLMResponse,
    LLMToolResult,
    TokenUsage,
)
from app.agent.tools.protocol import ToolExecution

logger = logging.getLogger(__name__)

_RUN_BUDGET_VALIDATION_MESSAGES = {
    "max_round_count": "最大调用轮数必须是正整数",
    "max_history_items": "历史容量必须是正整数",
    "max_call_count": "工具调用次数预算必须是非负整数",
    "max_total_tokens": "Token 总预算必须是正整数或 None",
    "max_run_seconds": "时间总预算必须是正数或 None",
}


class AgentRuntime:
    def __init__(self, gateway: LLMGateway, executor: ToolExecution):
        self._gateway = gateway
        self._executor = executor

    async def run_round(
            self,
            request: LLMRequest,
            *,
            stats: AgentRunStats | None = None,
            allow_tool_calls: bool = True,
            policy: BudgetPolicy | None = None,
            run_timeout: asyncio.Timeout | None = None,
            context: ExecutionContext
    ) -> tuple[LLMResponse, list[LLMToolResult]]:
        require_execution_context(context)
        if stats is None:
            stats = AgentRunStats(
                round_count=0,
                tool_call_count=0,
                known_usage=None,
                usage_reported_rounds=0,
            )

        self._ensure_token_budget(policy, stats)

        response = await self._gateway.generate(request)

        stats.round_count += 1
        if response.usage is not None:
            stats.usage_reported_rounds += 1
        stats.known_usage = self.merge_usage(
            stats.known_usage,
            response.usage
        )

        if run_timeout is not None and run_timeout.expired():
            raise asyncio.CancelledError

        if response.status != "completed":
            raise AgentModelNotCompletedError(
                AgentStopReason.MODEL_NOT_COMPLETED
            )

        function_calls = response.function_calls
        if not allow_tool_calls and function_calls:
            raise AgentRoundBudgetExceededError(
                AgentStopReason.ROUND_BUDGET_EXHAUSTED
            )

        if function_calls:
            if request.tool_choice == "none":
                raise AgentToolPrevalidationError("本次请求禁止调用工具", response)

            allowed_tools = {tool.name for tool in request.tools}
            if any(call.name not in allowed_tools for call in function_calls):
                raise AgentToolPrevalidationError("模型请求了本次请求未授权的工具", response)

            call_ids = {call.call_id for call in function_calls}
            if len(call_ids) != len(function_calls):
                raise AgentToolPrevalidationError("同一轮模型响应包含重复的工具调用 ID", response)

            if any(
                isinstance(item, (LLMFunctionCall, LLMToolResult)) and item.call_id in call_ids
                for item in request.history
            ):
                raise AgentToolPrevalidationError("工具调用 ID 与历史记录重复", response)

        if policy is not None and function_calls:
            policy.ensure_tool_capacity(
                used=stats.tool_call_count,
                requested=len(function_calls),
            )
            self._ensure_token_budget(policy, stats)

        tool_results: list[LLMToolResult] = []
        for function_call in function_calls:
            tool_result = await self._execute_tool(
                function_call,
                policy=policy,
                context=context,
            )

            tool_results.append(tool_result)
            stats.tool_call_count += 1

            if run_timeout is not None and run_timeout.expired():
                raise asyncio.CancelledError

        return response, tool_results

    async def run(
            self,
            request: LLMRequest,
            *,
            max_rounds: int = DEFAULT_MAX_ROUNDS,
            max_history_items: int = DEFAULT_MAX_HISTORY_ITEMS,
            max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
            max_total_tokens: int | None = None,
            max_run_seconds: float | None = None,
            max_tool_seconds: float | None = None,
            context: ExecutionContext
    ) -> AgentRunResult:
        require_execution_context(context)
        try:
            policy = BudgetPolicy(
                max_round_count=max_rounds,
                max_history_items=max_history_items,
                max_call_count=max_tool_calls,
                max_total_tokens=max_total_tokens,
                max_run_seconds=max_run_seconds,
                max_tool_seconds=max_tool_seconds,
            )
        except ValidationError as exc:
            location = exc.errors(include_url=False)[0]["loc"]
            field = next(iter(location), None)
            if not isinstance(field, str):
                raise
            message = _RUN_BUDGET_VALIDATION_MESSAGES.get(field)
            if message is None:
                raise
            raise ValueError(message) from exc

        stats = AgentRunStats(
            round_count=0,
            tool_call_count=0,
            known_usage=None,
            usage_reported_rounds=0,
        )

        loop = asyncio.get_running_loop()

        deadline = (
            loop.time() + policy.max_run_seconds
            if policy.max_run_seconds is not None
            else None
        )

        try:
            async with asyncio.timeout_at(deadline) as run_timeout:
                try:
                    history_context = ContextHistory(request.history)
                    history_context.ensure_within_limit(
                        policy.max_history_items,
                        additional_items=len(request.conversation_history),
                    )

                    for round_number in range(1, policy.max_round_count + 1):
                        allow_tool_calls = round_number < policy.max_round_count

                        round_request = request.model_copy(
                            update={"history": history_context.snapshot()}
                        )
                        if not allow_tool_calls:
                            round_request.tool_choice = "none"


                        round_response, tool_results = await self.run_round(
                            round_request,
                            stats=stats,
                            allow_tool_calls=allow_tool_calls,
                            policy=policy,
                            run_timeout=run_timeout,
                            context=context,
                        )


                        if not round_response.function_calls:
                            return AgentRunResult(
                                status=AgentRunStatus.COMPLETED,
                                stop_reason=AgentStopReason.NO_TOOL_CALLS,
                                final_response=round_response,
                                stats=stats,
                            )

                        history_context.append_round(
                            round_response,
                            tool_results
                        )
                        history_context.ensure_within_limit(
                            policy.max_history_items,
                            additional_items=len(request.conversation_history),
                        )
                except ContextCapacityExceededError:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=AgentStopReason.CONTEXT_CAPACITY_EXCEEDED,
                        stats=stats,
                    )
                except ContextIntegrityError:
                    return AgentRunResult(
                        status=AgentRunStatus.FAILED,
                        stop_reason=AgentStopReason.CONTEXT_INTEGRITY_ERROR,
                        stats=stats,
                    )
                except AgentRoundBudgetExceededError as exc:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=exc.code or AgentStopReason.ROUND_BUDGET_EXHAUSTED,
                        stats=stats,
                    )
                except ToolCallBudgetExceededError:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=AgentStopReason.TOOL_CALL_BUDGET_EXCEEDED,
                        stats=stats,
                    )
                except ToolExecutionTimeoutError:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=AgentStopReason.TOOL_TIMEOUT,
                        stats=stats,
                    )
                except TokenBudgetExceededError:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=AgentStopReason.TOKEN_BUDGET_EXCEEDED,
                        stats=stats,
                    )
                except TokenUsageUnavailableError:
                    return AgentRunResult(
                        status=AgentRunStatus.STOPPED,
                        stop_reason=AgentStopReason.TOKEN_USAGE_UNAVAILABLE,
                        stats=stats,
                    )
                except AgentModelNotCompletedError as exc:
                    return AgentRunResult(
                        status=AgentRunStatus.FAILED,
                        stop_reason=exc.code or AgentStopReason.MODEL_NOT_COMPLETED,
                        stats=stats,
                    )
                except AgentToolPrevalidationError as exc:
                    logger.warning("Agent 工具调用被预校验拒绝：%s", exc)
                    return AgentRunResult(
                        status=AgentRunStatus.FAILED,
                        stop_reason=AgentStopReason.INTERNAL_ERROR,
                        rejected_response=exc.response,
                        stats=stats,
                    )
                except LLMGatewayError:
                    return AgentRunResult(
                        status=AgentRunStatus.FAILED,
                        stop_reason=AgentStopReason.GATEWAY_ERROR,
                        stats=stats,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Agent Run 执行失败")
                    return AgentRunResult(
                        status=AgentRunStatus.FAILED,
                        stop_reason=AgentStopReason.INTERNAL_ERROR,
                        stats=stats,
                    )

        except TimeoutError:
            return AgentRunResult(
                status=AgentRunStatus.STOPPED,
                stop_reason=AgentStopReason.RUN_TIMEOUT,
                stats=stats,
            )

        return AgentRunResult(
            status=AgentRunStatus.STOPPED,
            stop_reason=AgentStopReason.ROUND_BUDGET_EXHAUSTED,
            stats=stats,
        )

    async def _execute_tool(
            self,
            function_call: LLMFunctionCall,
            *,
            policy: BudgetPolicy | None,
            context: ExecutionContext
    ) -> LLMToolResult:
        if policy is None or policy.max_tool_seconds is None:
            return await self._executor.execute(function_call, context)

        try:
            async with asyncio.timeout(policy.max_tool_seconds) as tool_timeout:
                try:
                    result = await self._executor.execute(function_call, context)

                except TimeoutError as exc:
                    raise RuntimeError(
                        "工具内部操作超时"
                    ) from exc

                if tool_timeout.expired():
                    raise asyncio.CancelledError
                return result

        except TimeoutError as exc:
            raise ToolExecutionTimeoutError(
                "工具执行时间预算耗尽"
            ) from exc

    @staticmethod
    def merge_usage(
            accumulated: TokenUsage | None,
            current: TokenUsage | None,
    ) -> TokenUsage | None:
        if accumulated is None:
            return current.model_copy() if current is not None else None
        if current is None:
            return accumulated.model_copy()
        return TokenUsage(
            input_tokens=accumulated.input_tokens + current.input_tokens,
            output_tokens=accumulated.output_tokens + current.output_tokens,
            total_tokens=accumulated.total_tokens + current.total_tokens,
        )

    @staticmethod
    def _ensure_token_budget(
            policy: BudgetPolicy | None,
            stats: AgentRunStats,
    ) -> None:
        if policy is None:
            return

        policy.ensure_total_tokens(
            used=(
                stats.known_usage.total_tokens
                if stats.known_usage is not None
                else 0
            ),
            usage_complete=(
                    stats.usage_reported_rounds
                    == stats.round_count
            ),
        )


