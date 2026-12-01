
from app.agent.protocol import (
    LLMContextItem,
    LLMFunctionCall,
    LLMToolResult,
    LLMReplayItem,
)

from app.agent.context.errors import ContextIntegrityError


def validate_history(
    history: list[LLMContextItem],
) -> None:

    seen_call_ids: set[str] = set()
    pending_call_id: str | None = None

    for item in history:
        if isinstance(item, LLMFunctionCall):
            if item.call_id in seen_call_ids:
                raise ContextIntegrityError(
                    f"历史中重复出现工具调用 ID: {item.call_id}"
                )
            seen_call_ids.add(item.call_id)

            if pending_call_id is not None:
                raise ContextIntegrityError(
                    f"工具调用 {pending_call_id} 尚未配对结果"
                    f"就出现了新的调用 {item.call_id}"
                )
            pending_call_id = item.call_id
            continue

        if isinstance(item, LLMToolResult):
            if pending_call_id is None:
                raise ContextIntegrityError(
                    f"孤立的工具结果，没有对应的工具调用: {item.call_id}"
                )
            if item.call_id != pending_call_id:
                raise ContextIntegrityError(
                    f"工具结果与调用 ID 不匹配: "
                    f"期望 {pending_call_id}, 实际 {item.call_id}"
                )
            pending_call_id = None
            continue

        if isinstance(item, LLMReplayItem):
            if pending_call_id is not None:
                raise ContextIntegrityError(
                    f"工具调用 {pending_call_id} 与结果之间插入了非配对项"
                )
            continue

        raise ContextIntegrityError("历史中包含不支持的上下文对象")

    if pending_call_id is not None:
        raise ContextIntegrityError(
            f"工具调用缺少对应结果: {pending_call_id}"
        )
