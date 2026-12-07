"""ConversationService.load_run_history 验收测试。

覆盖 7 项验收清单：
1. 首次对话：没有历史消息时返回空列表
2. 已存在两轮对话：返回四条历史消息
3. limit=2：只返回最近两条历史消息
4. 当前轮消息不进入历史
5. 跨用户读取被拒绝
6. 非法 limit 抛出 ValueError
7. 方法执行结束后不存在未结束的事务
"""

from uuid import UUID, uuid4
from typing import Any

import pytest

from app.core.exceptions import ConversationNotFoundError
from app.infrastructure.database.models import Conversation, Message, User
from app.modules.conversations.application.models import BeginRunResult
from app.modules.conversations.application.service.conversation_service import (
    ConversationService,
)


# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------


async def create_user(
    factory,
    user_id: UUID,
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="load_run_history 测试用户",
                    email=f"loadhistory-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


async def create_conversation(
    factory,
    conversation_id: UUID,
    user_id: UUID,
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                Conversation(
                    id=conversation_id,
                    user_id=user_id,
                    title="load_run_history 测试会话",
                )
            )


async def seed_two_rounds(factory, conversation_id: UUID) -> None:
    """写入两轮完整历史消息，sequence 1~4。"""
    messages: list[Message] = []
    for turn, run_id in enumerate((uuid4(), uuid4()), start=1):
        base = (turn - 1) * 2 + 1
        messages.extend([
            Message(
                conversation_id=conversation_id,
                sequence=base,
                role="user",
                content=f"历史提问 {turn}",
                run_id=run_id,
            ),
            Message(
                conversation_id=conversation_id,
                sequence=base + 1,
                role="assistant",
                content=f"历史回答 {turn}",
                run_id=run_id,
                run_status="completed",
            ),
        ])

    async with factory() as session:
        async with session.begin():
            session.add_all(messages)


async def seed_current_round(
    factory,
    conversation_id: UUID,
    user_message_sequence: int,
) -> None:
    """写入当前轮的用户消息与占位助手消息。"""
    run_id = uuid4()
    async with factory() as session:
        async with session.begin():
            session.add_all([
                Message(
                    conversation_id=conversation_id,
                    sequence=user_message_sequence,
                    role="user",
                    content="当前轮提问",
                    run_id=run_id,
                ),
                Message(
                    conversation_id=conversation_id,
                    sequence=user_message_sequence + 1,
                    role="assistant",
                    content=None,
                    run_id=run_id,
                    run_status="pending",
                ),
            ])


def make_execution(
    *,
    conversation_id: UUID,
    user_id: UUID,
    user_message_sequence: int = 5,
) -> BeginRunResult:
    return BeginRunResult(
        conversation_id=conversation_id,
        user_id=user_id,
        run_id=uuid4(),
        user_message_id=uuid4(),
        assistant_message_id=uuid4(),
        user_message_sequence=user_message_sequence,
    )


# ---------------------------------------------------------------------------
# 1. 首次对话：返回空列表
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_first_conversation_returns_empty(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.load_run_history(
            execution=make_execution(
                conversation_id=conversation_id,
                user_id=user_id,
                user_message_sequence=1,
            ),
            limit=10,
        )

    assert result == []


# ---------------------------------------------------------------------------
# 2. 已存在两轮对话：返回四条历史消息
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_two_rounds_return_four_messages(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)
    await seed_two_rounds(session_factory, conversation_id)

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.load_run_history(
            execution=make_execution(
                conversation_id=conversation_id,
                user_id=user_id,
            ),
            limit=10,
        )

    assert [message.sequence for message in result] == [1, 2, 3, 4]
    assert [message.content for message in result] == [
        "历史提问 1", "历史回答 1", "历史提问 2", "历史回答 2",
    ]


# ---------------------------------------------------------------------------
# 3. limit=2：只返回最近两条历史消息
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_limit_two_returns_recent_two(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)
    await seed_two_rounds(session_factory, conversation_id)

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.load_run_history(
            execution=make_execution(
                conversation_id=conversation_id,
                user_id=user_id,
            ),
            limit=2,
        )

    assert [message.sequence for message in result] == [3, 4]
    assert [message.content for message in result] == [
        "历史提问 2", "历史回答 2",
    ]


# ---------------------------------------------------------------------------
# 4. 当前轮消息不进入历史
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_excludes_current_run_messages(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)
    await seed_two_rounds(session_factory, conversation_id)
    await seed_current_round(
        session_factory, conversation_id, user_message_sequence=5
    )

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.load_run_history(
            execution=make_execution(
                conversation_id=conversation_id,
                user_id=user_id,
            ),
            limit=10,
        )

    assert len(result) == 4
    assert all(message.sequence < 5 for message in result)
    assert all(message.content != "当前轮提问" for message in result)


# ---------------------------------------------------------------------------
# 5. 跨用户读取：拒绝
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_rejects_cross_user_read(session_factory):
    owner_id = uuid4()
    intruder_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, owner_id)
    await create_user(session_factory, intruder_id)
    await create_conversation(session_factory, conversation_id, owner_id)
    await seed_two_rounds(session_factory, conversation_id)

    async with session_factory() as session:
        service = ConversationService(session)
        with pytest.raises(ConversationNotFoundError) as exc_info:
            await service.load_run_history(
                execution=make_execution(
                    conversation_id=conversation_id,
                    user_id=intruder_id,
                ),
                limit=10,
            )
        assert exc_info.value.args == ("未找到对应对话",)


# ---------------------------------------------------------------------------
# 6. 非法 limit：ValueError
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, -1, -5, 1.0, 1.5, True, False, "2", None])
async def test_load_run_history_rejects_invalid_limit(
    session_factory,
    limit: Any,
):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        service = ConversationService(session)
        with pytest.raises(ValueError, match="limit 必须是正整数"):
            await service.load_run_history(
                execution=make_execution(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    user_message_sequence=1,
                ),
                limit=limit,
            )
        assert not session.in_transaction()


# ---------------------------------------------------------------------------
# 7. 方法结束后不存在未结束的事务
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_load_run_history_leaves_no_open_transaction(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)
    await seed_two_rounds(session_factory, conversation_id)

    async with session_factory() as session:
        service = ConversationService(session)

        await service.load_run_history(
            execution=make_execution(
                conversation_id=conversation_id,
                user_id=user_id,
            ),
            limit=10,
        )
        assert not session.in_transaction()
        assert not session.in_nested_transaction()

        with pytest.raises(ConversationNotFoundError):
            await service.load_run_history(
                execution=make_execution(
                    conversation_id=conversation_id,
                    user_id=uuid4(),
                ),
                limit=10,
            )
        assert not session.in_transaction()
        assert not session.in_nested_transaction()
