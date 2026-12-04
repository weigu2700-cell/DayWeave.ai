"""MessageRepository.list_recent_messages 取游标之前最近 N 条并保持正序。"""

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.database.models import Conversation, Message, User
from app.modules.conversations.infrastructure.message_repository import (
    MessageRepository,
)


async def prepare_messages(
    factory: async_sessionmaker[AsyncSession],
    count: int,
):
    user_id = uuid4()
    conversation_id = uuid4()
    async with factory() as session, session.begin():
        session.add(
            User(
                id=user_id,
                display_name="list_recent_messages 测试用户",
                email=f"recent-{user_id.hex}@example.com",
                password_hash="test-only",
                timezone="UTC",
            )
        )
        await session.flush()
        session.add(
            Conversation(
                id=conversation_id,
                user_id=user_id,
                title="list_recent_messages 测试会话",
            )
        )
        await session.flush()
        for sequence in range(1, count + 1):
            session.add(
                Message(
                    conversation_id=conversation_id,
                    sequence=sequence,
                    role="user",
                    content=f"msg-{sequence}",
                )
            )
    return conversation_id


@pytest.mark.asyncio
async def test_list_recent_messages_returns_latest_n_in_ascending_order(
    session_factory,
):
    conversation_id = await prepare_messages(session_factory, 10)

    async with session_factory() as session:
        repository = MessageRepository(session)
        messages = await repository.list_recent_messages(
            conversation_id=conversation_id,
            before_sequence=11,
            limit=6,
        )

    assert [message.sequence for message in messages] == [5, 6, 7, 8, 9, 10]
    assert [message.content for message in messages] == [
        f"msg-{sequence}" for sequence in range(5, 11)
    ]


@pytest.mark.asyncio
async def test_list_recent_messages_honors_before_sequence(session_factory):
    conversation_id = await prepare_messages(session_factory, 10)

    async with session_factory() as session:
        repository = MessageRepository(session)
        messages = await repository.list_recent_messages(
            conversation_id=conversation_id,
            before_sequence=5,
            limit=3,
        )

    assert [message.sequence for message in messages] == [2, 3, 4]


@pytest.mark.asyncio
async def test_list_recent_messages_returns_empty_before_first_sequence(
    session_factory,
):
    conversation_id = await prepare_messages(session_factory, 10)

    async with session_factory() as session:
        repository = MessageRepository(session)
        messages = await repository.list_recent_messages(
            conversation_id=conversation_id,
            before_sequence=1,
            limit=6,
        )

    assert messages == []
