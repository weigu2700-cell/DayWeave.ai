
import json
from collections.abc import Sequence

from app.agent.protocol import LLMMessage
from app.modules.conversations.model.message import Message

_HISTORY_LABEL = "[服务端历史业务记录]"

_RUN_STATUS_HINTS = {
    "completed": "运行完成",
    "stopped": "运行中止",
    "failed": "运行失败",
}

_FINISHED_RUN_STATUSES = frozenset(_RUN_STATUS_HINTS)


def _has_business_info(message: Message) -> bool:
    return (
        message.business_state is not None
        or message.business_result is not None
    )


def _build_status_hint(message: Message) -> str:
    hint = _RUN_STATUS_HINTS.get(message.run_status or "", "助手未返回文本")
    details = []

    if message.run_status:
        details.append(f"运行状态: {message.run_status}")
    if message.stop_reason:
        details.append(f"停止原因: {message.stop_reason}")

    if details:
        return f"{hint}（{'，'.join(details)}）"
    return hint


def build_conversation_history(
    messages: Sequence[Message],
) -> list[LLMMessage]:

    conversation_history: list[LLMMessage] = []

    for message in messages:

        if message.role == "user":
            if message.content is None or not message.content.strip():
                continue
            conversation_history.append(
                LLMMessage(role="user", content=message.content)
            )
            continue

        if message.run_status == "pending":
            continue

        content = message.content
        if content is None or not content.strip():
            content = _build_status_hint(message)

        if _has_business_info(message):
            content = (
                f"{content}\n\n"
                f"{_HISTORY_LABEL} "
                f"business_state: {json.dumps(message.business_state, ensure_ascii=False)}\n"
                f"business_result: {json.dumps(message.business_result, ensure_ascii=False)}"
            )

        conversation_history.append(
            LLMMessage(role="assistant", content=content)
        )

    return conversation_history

def _is_complete_turn(user: Message, assistant: Message) -> bool:
    if user.role != "user" or assistant.role != "assistant":
        return False
    if user.run_id is None or user.run_id != assistant.run_id:
        return False
    if assistant.sequence != user.sequence + 1:
        return False
    if user.content is None or not user.content.strip():
        return False
    return assistant.run_status in _FINISHED_RUN_STATUSES


def select_complete_turns(
    messages: Sequence[Message],
    *,
    max_turns: int,
) -> list[Message]:
    if max_turns <= 0:
        raise ValueError("max_turns 必须大于 0")

    turns: list[tuple[Message, Message]] = []
    index = 0
    while index < len(messages) - 1:
        user = messages[index]
        assistant = messages[index + 1]
        if _is_complete_turn(user, assistant):
            turns.append((user, assistant))
            index += 2
        else:
            index += 1

    selected = turns[-max_turns:]
    return [
        message
        for user, assistant in selected
        for message in (user, assistant)
    ]
