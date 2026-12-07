"""ConversationService.finish_run 验收测试（8 项）。

1. 正常结束：pending → completed
2. 运行超时：pending → stopped，保留已确认的业务结果
3. 运行异常：pending → failed
4. 重复完成：拒绝覆盖已经结束的消息
5. 错误 Run ID：拒绝更新
6. 跨用户操作：拒绝更新
7. 事务失败：消息状态与会话更新时间一起回滚
8. 再次执行：finish_run 成功后允许下一次 begin_run
"""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import (
    ConversationNotFoundError,
    ConversationRunStateError,
)
from app.infrastructure.database.models import Conversation, Message, User
from app.modules.conversations.application.models import (
    BeginRunResult,
    FinishRunRequest,
)
from app.modules.conversations.application.service.conversation_service import (
    ConversationService,
)

# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------

async def prepare_conversation(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[UUID, UUID]:
    user_id = uuid4()
    conversation_id = uuid4()
    async with factory() as session, session.begin():
        session.add(
            User(
                id=user_id,
                display_name="finish_run 测试用户",
                email=f"finishrun-{user_id.hex}@example.com",
                password_hash="test-only",
                timezone="UTC",
            )
        )
        await session.flush()
        session.add(
            Conversation(
                id=conversation_id,
                user_id=user_id,
                title="finish_run 测试会话",
            )
        )
    return user_id, conversation_id


async def start_run(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
    user_id: UUID,
    content: str = "提问",
) -> BeginRunResult:
    async with factory() as session:
        return await ConversationService(session).begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content=content,
        )


async def finish(
    factory: async_sessionmaker[AsyncSession],
    execution: BeginRunResult,
    request: FinishRunRequest,
    *,
    session: AsyncSession | None = None,
) -> None:
    """调用 finish_run；传入 session 时复用该会话（用于注入故障）。"""
    if session is not None:
        await ConversationService(session).finish_run(
            execution=execution, request=request
        )
        return
    async with factory() as call_session:
        await ConversationService(call_session).finish_run(
            execution=execution, request=request
        )


def make_request(**overrides) -> FinishRunRequest:
    values = {
        "content": "最终回答",
        "run_status": "completed",
        "stop_reason": "no_tool_calls",
        "business_state": "reported",
        "business_result": {"ok": True},
    }
    values.update(overrides)
    return FinishRunRequest(**values)


async def get_message(
    factory: async_sessionmaker[AsyncSession],
    message_id: UUID,
) -> Message | None:
    async with factory() as session:
        return await session.get(Message, message_id)


async def get_conversation(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
) -> Conversation | None:
    async with factory() as session:
        return await session.get(Conversation, conversation_id)


async def count_messages(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
) -> int:
    async with factory() as session:
        return await session.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        ) or 0


# ---------------------------------------------------------------------------
# 1. 正常结束：pending → completed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_normal_completion(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)

    assert execution.user_id == user_id

    await finish(session_factory, execution, make_request())

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "completed"
    assert message.stop_reason == "no_tool_calls"
    assert message.content == "最终回答"
    assert message.business_state == "reported"
    assert message.business_result == {"ok": True}


# ---------------------------------------------------------------------------
# 2. 运行超时：pending → stopped，保留已确认的业务结果
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_timeout_keeps_confirmed_business_result(
    session_factory,
):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)
    confirmed_result = {
        "status": "partial",
        "creations": [{"task_id": str(uuid4()), "state": "created"}],
        "scheduling": {"state": "succeeded"},
    }

    await finish(
        session_factory,
        execution,
        make_request(
            content="超时前的部分回答",
            run_status="stopped",
            stop_reason="run_timeout",
            business_state="reported",
            business_result=confirmed_result,
        ),
    )

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "stopped"
    assert message.stop_reason == "run_timeout"
    assert message.content == "超时前的部分回答"
    assert message.business_state == "reported"
    assert message.business_result == confirmed_result


# ---------------------------------------------------------------------------
# 3. 运行异常：pending → failed
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_failure_marks_message_failed(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)

    await finish(
        session_factory,
        execution,
        make_request(
            content=None,
            run_status="failed",
            stop_reason="internal_error",
            business_state="not_attempted",
            business_result=None,
        ),
    )

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "failed"
    assert message.stop_reason == "internal_error"
    assert message.content is None
    assert message.business_state == "not_attempted"
    assert message.business_result is None


# ---------------------------------------------------------------------------
# 4. 重复完成：拒绝覆盖已经结束的消息
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_rejects_duplicate_completion(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)

    await finish(
        session_factory,
        execution,
        make_request(content="第一次回答", run_status="completed"),
    )

    with pytest.raises(ConversationRunStateError):
        await finish(
            session_factory,
            execution,
            make_request(content="第二次回答", run_status="failed"),
        )

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.content == "第一次回答"
    assert message.run_status == "completed"


# ---------------------------------------------------------------------------
# 5. 错误 Run ID：拒绝更新
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_rejects_wrong_run_id(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)
    wrong_execution = replace(execution, run_id=uuid4())

    with pytest.raises(ConversationRunStateError):
        await finish(session_factory, wrong_execution, make_request())

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "pending"
    assert message.content is None
    assert message.run_id == execution.run_id


# ---------------------------------------------------------------------------
# 6. 跨用户操作：拒绝更新
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_rejects_cross_user_operation(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)
    foreign_execution = replace(execution, user_id=uuid4())

    with pytest.raises(ConversationNotFoundError) as exc_info:
        await finish(session_factory, foreign_execution, make_request())

    assert exc_info.value.args == ("未找到对话",)
    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "pending"
    assert message.content is None


# ---------------------------------------------------------------------------
# 7. 事务失败：消息状态与会话更新时间一起回滚
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_rolls_back_message_and_conversation_time_together(
    session_factory,
    monkeypatch,
):
    user_id, conversation_id = await prepare_conversation(session_factory)
    execution = await start_run(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        updated_at_before = conversation.updated_at

    async with session_factory() as session:
        async def failing_flush():
            raise RuntimeError("模拟事务失败")

        monkeypatch.setattr(session, "flush", failing_flush)

        with pytest.raises(RuntimeError, match="模拟事务失败"):
            await finish(
                session_factory,
                execution,
                make_request(content="不会落库的回答"),
                session=session,
            )

    message = await get_message(
        session_factory, execution.assistant_message_id
    )
    assert message is not None
    assert message.run_status == "pending"
    assert message.content is None

    conversation = await get_conversation(session_factory, conversation_id)
    assert conversation is not None
    assert conversation.updated_at == updated_at_before


# ---------------------------------------------------------------------------
# 8. 再次执行：finish_run 成功后允许下一次 begin_run
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_run_allows_next_begin_run(session_factory):
    user_id, conversation_id = await prepare_conversation(session_factory)
    first_execution = await start_run(
        session_factory, conversation_id, user_id, "第一轮提问"
    )

    await finish(session_factory, first_execution, make_request())

    second_execution = await start_run(
        session_factory, conversation_id, user_id, "第二轮提问"
    )

    assert second_execution.run_id != first_execution.run_id
    assert second_execution.assistant_message_id != (
        first_execution.assistant_message_id
    )
    assert await count_messages(session_factory, conversation_id) == 4

    second_assistant = await get_message(
        session_factory, second_execution.assistant_message_id
    )
    assert second_assistant is not None
    assert second_assistant.run_status == "pending"
    assert second_assistant.run_id == second_execution.run_id
