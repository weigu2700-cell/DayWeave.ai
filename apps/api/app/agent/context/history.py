from app.agent.context import validator
from app.agent.context.errors import (
    ContextCapacityExceededError,
    ContextIntegrityError,
)
from app.agent.protocol import (
    LLMContextItem,
    LLMFunctionCall,
    LLMResponse,
    LLMToolResult,
)


class ContextHistory:
    def __init__(self, history: list[LLMContextItem]) -> None:
        copied_history = list(history)
        validator.validate_history(copied_history)
        self._history = copied_history

    def snapshot(self) -> list[LLMContextItem]:
        return list(self._history)

    @staticmethod
    def merge_round_history(
        response: LLMResponse,
        tool_results: list[LLMToolResult],
    ) -> list[LLMContextItem]:
        call_ids = [
            call.call_id
            for call in response.function_calls
        ]

        expected_ids = set(call_ids)

        if len(expected_ids) != len(call_ids):
            raise ContextIntegrityError(
                "同一轮模型响应包含重复的工具调用 ID"
            )

        result_ids = [
            result.call_id
            for result in tool_results
        ]

        actual_ids = set(result_ids)

        if len(actual_ids) != len(result_ids):
            raise ContextIntegrityError(
                "同一轮工具结果包含重复的调用 ID"
            )

        missing_ids = expected_ids - actual_ids
        if missing_ids:
            raise ContextIntegrityError(
                f"缺少对应工具结果: {sorted(missing_ids)[0]}"
            )

        extra_ids = actual_ids - expected_ids
        if extra_ids:
            raise ContextIntegrityError(
                f"存在没有对应调用的工具结果: {sorted(extra_ids)[0]}"
            )

        result_by_call_id = {
            result.call_id: result for result in tool_results
        }

        history_items: list[LLMContextItem] = []
        for response_item in response.output_items:
            if isinstance(response_item, LLMFunctionCall):
                history_items.append(response_item)
                history_items.append(
                    result_by_call_id[response_item.call_id]
                )
            else:
                history_items.append(response_item)

        return history_items

    def append_round(
        self,
        response: LLMResponse,
        tool_results: list[LLMToolResult],
    ) -> None:
        round_items = ContextHistory.merge_round_history(
            response,
            tool_results,
        )
        candidate_history = list(self._history)
        candidate_history.extend(round_items)

        validator.validate_history(candidate_history)

        self._history = candidate_history

    def ensure_within_limit(
            self,
            max_items: int,
            *,
            additional_items: int = 0,
    ) -> None:
        if additional_items < 0:
            raise ContextIntegrityError(
                "对话上下文长度必须大于等于0"
            )
        history_count = len(self._history) + additional_items
        if history_count > max_items:
            raise ContextCapacityExceededError(
                f"历史数量超过容量限制: {history_count} > {max_items}"
            )
