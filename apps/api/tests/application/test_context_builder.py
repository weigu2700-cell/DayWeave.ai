from app.agent.protocol import LLMMessage
from app.modules.assistant.application.context_builder import (
    build_conversation_history,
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
) -> Message:
    return Message(
        role=role,
        content=content,
        run_status=run_status,
        stop_reason=stop_reason,
        business_state=business_state,
        business_result=business_result,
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
