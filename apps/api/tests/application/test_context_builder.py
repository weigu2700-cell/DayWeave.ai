from uuid import uuid4

import pytest

from app.agent.protocol import LLMMessage
from app.modules.assistant.application.context_builder import (
    build_conversation_history,
    select_complete_turns,
)
from app.modules.conversations.model.conversation import Conversation  # noqa: F401
from app.modules.conversations.model.message import Message


def make_message(
    *,
    role: str,
    content: str | None,
    run_status: str | None = None,
    stop_reason: str | None = None,
    business_state: str | None = None,
    business_result: dict | None = None,
    run_id=None,
    sequence: int = 0,
) -> Message:
    return Message(
        role=role,
        content=content,
        run_status=run_status,
        stop_reason=stop_reason,
        business_state=business_state,
        business_result=business_result,
        run_id=run_id,
        sequence=sequence,
    )


def make_turn(
    sequence: int,
    *,
    run_id=None,
    user_content: str | None = "提问",
    assistant_content: str | None = "回答",
    assistant_status: str | None = "completed",
) -> tuple[Message, Message]:
    run_id = run_id if run_id is not None else uuid4()
    return (
        make_message(
            role="user", content=user_content, run_id=run_id,
            sequence=sequence,
        ),
        make_message(
            role="assistant",
            content=assistant_content,
            run_status=assistant_status,
            run_id=run_id,
            sequence=sequence + 1,
        ),
    )


def test_normal_user_message_keeps_original_text():
    message = make_message(role="user", content="今天有什么安排？")

    result = build_conversation_history([message])

    assert result == [LLMMessage(role="user", content="今天有什么安排？")]


def test_normal_assistant_message_keeps_original_text():
    message = make_message(
        role="assistant",
        content="你今天下午有空吗？",
        run_status="completed",
    )

    result = build_conversation_history([message])

    assert result == [LLMMessage(role="assistant", content="你今天下午有空吗？")]


def test_pending_assistant_message_is_excluded():
    message = make_message(
        role="assistant",
        content="尚未生成的回复",
        run_status="pending",
    )

    assert build_conversation_history([message]) == []


def test_no_text_but_successful_business_result_is_kept():
    message = make_message(
        role="assistant",
        content=None,
        run_status="completed",
        business_state="reported",
        business_result={
            "status": "succeeded",
            "creations": [{"task_id": "task-1", "state": "created"}],
        },
    )

    result = build_conversation_history([message])

    assert len(result) == 1
    assert result[0].role == "assistant"
    assert result[0].content
    assert '"status": "succeeded"' in result[0].content
    assert "task-1" in result[0].content
    assert "[服务端历史业务记录]" in result[0].content


def test_no_text_with_unknown_business_result_keeps_unknown_state():
    message = make_message(
        role="assistant",
        content="",
        run_status="completed",
        business_state="unknown",
        business_result=None,
    )

    result = build_conversation_history([message])

    assert len(result) == 1
    assert 'business_state: "unknown"' in result[0].content
    assert "business_result: null" in result[0].content


def test_no_text_with_failed_run_keeps_failure_hint():
    message = make_message(
        role="assistant",
        content="   \n\t",
        run_status="failed",
        stop_reason="gateway_error",
        business_state="not_attempted",
    )

    result = build_conversation_history([message])

    assert len(result) == 1
    assert "运行失败" in result[0].content
    assert "failed" in result[0].content
    assert "gateway_error" in result[0].content


def test_blank_user_message_is_skipped():
    for content in (None, "", "   \n\t"):
        message = make_message(role="user", content=content)

        assert build_conversation_history([message]) == []


def test_mixed_messages_keep_order_and_do_not_mutate_input():
    messages = [
        make_message(role="user", content="第一个问题"),
        make_message(role="assistant", content="占位", run_status="pending"),
        make_message(
            role="assistant",
            content="已安排",
            run_status="completed",
            business_state="reported",
            business_result={"ok": True},
        ),
        make_message(role="user", content="   "),
        make_message(
            role="assistant",
            content=None,
            run_status="failed",
            stop_reason="run_timeout",
        ),
    ]
    original = [
        (
            message.role,
            message.content,
            message.run_status,
            message.stop_reason,
            message.business_state,
            message.business_result,
        )
        for message in messages
    ]

    result = build_conversation_history(messages)

    assert [item.role for item in result] == ["user", "assistant", "assistant"]
    assert result[0].content == "第一个问题"
    assert result[1].content.startswith("已安排")
    assert "运行失败" in result[2].content
    assert [
        (
            message.role,
            message.content,
            message.run_status,
            message.stop_reason,
            message.business_state,
            message.business_result,
        )
        for message in messages
    ] == original


# ---------------------------------------------------------------------------
# select_complete_turns：有效完整轮次
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("max_turns", [0, -1, -5])
@pytest.mark.parametrize("has_messages", [False, True])
def test_select_complete_turns_rejects_non_positive_max_turns(
    max_turns: int, has_messages: bool,
):
    messages = list(make_turn(1)) if has_messages else []
    with pytest.raises(ValueError, match="max_turns 必须大于 0"):
        select_complete_turns(messages, max_turns=max_turns)


def test_select_complete_turns_returns_valid_turn_in_order():
    user, assistant = make_turn(1)

    assert select_complete_turns([user, assistant], max_turns=5) == [
        user, assistant,
    ]


def test_select_complete_turns_limits_to_most_recent_turns():
    first = make_turn(1)
    second = make_turn(3)
    third = make_turn(5)

    result = select_complete_turns(
        [*first, *second, *third], max_turns=2
    )

    assert result == [*second, *third]


def test_select_complete_turns_rejects_wrong_role_order():
    run_id = uuid4()
    assistant_first = make_message(
        role="assistant", content="回答", run_status="completed",
        run_id=run_id, sequence=1,
    )
    user_second = make_message(
        role="user", content="提问", run_id=run_id, sequence=2
    )
    assert select_complete_turns(
        [assistant_first, user_second], max_turns=5
    ) == []

    user, _ = make_turn(1, run_id=run_id)
    another_user = make_message(
        role="user", content="另一个提问", run_id=run_id, sequence=2
    )
    assert select_complete_turns([user, another_user], max_turns=5) == []


def test_select_complete_turns_rejects_missing_or_mismatched_run_id():
    missing_user = make_message(
        role="user", content="提问", run_id=None, sequence=1
    )
    missing_assistant = make_message(
        role="assistant", content="回答", run_status="completed",
        run_id=None, sequence=2,
    )
    assert select_complete_turns(
        [missing_user, missing_assistant], max_turns=5
    ) == []

    user, _ = make_turn(1)
    mismatched = make_message(
        role="assistant", content="回答", run_status="completed",
        run_id=uuid4(), sequence=2,
    )
    assert select_complete_turns([user, mismatched], max_turns=5) == []


def test_select_complete_turns_rejects_non_consecutive_sequence():
    user, _ = make_turn(1)
    assistant = make_message(
        role="assistant", content="回答", run_status="completed",
        run_id=user.run_id, sequence=3,
    )

    assert select_complete_turns([user, assistant], max_turns=5) == []


def test_select_complete_turns_rejects_blank_user_content():
    for content in (None, "", "  \n\t"):
        turn = make_turn(1, user_content=content)
        assert select_complete_turns(list(turn), max_turns=5) == []


def test_select_complete_turns_accepts_finished_statuses():
    for status in ("completed", "stopped", "failed"):
        turn = make_turn(1, assistant_status=status)
        assert select_complete_turns(list(turn), max_turns=5) == list(turn)


def test_select_complete_turns_rejects_unfinished_status():
    for status in (None, "pending"):
        turn = make_turn(1, assistant_status=status)
        assert select_complete_turns(list(turn), max_turns=5) == []


def test_select_complete_turns_allows_empty_assistant_content():
    for content in (None, "", "  \n\t"):
        turn = make_turn(1, assistant_content=content)
        assert select_complete_turns(list(turn), max_turns=5) == list(turn)


def test_select_complete_turns_skips_invalid_messages_between_turns():
    valid = make_turn(1)
    orphan = make_message(
        role="assistant", content="孤立消息", run_status="completed",
        run_id=uuid4(), sequence=3,
    )
    later = make_turn(4)

    result = select_complete_turns(
        [*valid, orphan, *later], max_turns=5
    )

    assert result == [*valid, *later]
