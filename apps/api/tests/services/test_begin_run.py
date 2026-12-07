"""ConversationService.begin_run 验收测试。

覆盖 9 项验收清单：
1. 空会话首次执行生成 sequence 1、2
2. 已有历史消息时从最大序号继续分配
3. 跨用户访问被拒绝且不新增消息
4. 已有 pending 消息被拒绝且不新增消息
5. 同会话两个并发请求只有一个获得执行资格
6. 不同会话并发请求均可获得执行资格
7. 第二条消息写入失败时整个事务回滚
8. 两条消息的 run_id 一致
9. 会话 updated_at 正确更新
"""

import asyncio
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.exceptions import ConversationBusyError, ConversationNotFoundError
from app.infrastructure.database.models import Conversation, Message, User
from app.modules.conversations.application.service.conversation_service import (
    ConversationService,
)


# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------

async def create_user(
    factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="begin_run 测试用户",
                    email=f"beginrun-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


async def create_conversation(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
    user_id: UUID,
    *,
    updated_at: datetime | None = None,
) -> None:
    async with factory() as session:
        async with session.begin():
            conversation = Conversation(
                id=conversation_id,
                user_id=user_id,
                title="begin_run 测试会话",
            )
            if updated_at is not None:
                conversation.updated_at = updated_at
            session.add(conversation)


async def list_messages(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
) -> list[Message]:
    async with factory() as session:
        operation = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence)
        )
        return list((await session.scalars(operation)).all())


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


def make_engine():
    url = make_url(settings.database_url)
    if url.database != "dayweave_test":
        raise RuntimeError("并发测试必须使用 dayweave_test 数据库")
    return create_async_engine(url, isolation_level="READ COMMITTED")


# ---------------------------------------------------------------------------
# 1. 空会话首次执行：生成 sequence 1、2
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_empty_conversation_generates_sequence_1_and_2(
    session_factory,
):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content="你好",
        )

    assert result.conversation_id == conversation_id

    messages = await list_messages(session_factory, conversation_id)
    assert len(messages) == 2
    assert [message.sequence for message in messages] == [1, 2]

    user_message, assistant_message = messages
    assert user_message.role == "user"
    assert user_message.content == "你好"
    assert user_message.run_status is None

    assert assistant_message.role == "assistant"
    assert assistant_message.content is None
    assert assistant_message.run_status == "pending"


# ---------------------------------------------------------------------------
# 2. 已有历史消息：从最大序号继续分配
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_continues_from_max_sequence(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        async with session.begin():
            session.add_all([
                Message(
                    conversation_id=conversation_id,
                    sequence=1,
                    role="user",
                    content="历史提问 1",
                ),
                Message(
                    conversation_id=conversation_id,
                    sequence=2,
                    role="assistant",
                    content="历史回答 1",
                    run_status="done",
                ),
                Message(
                    conversation_id=conversation_id,
                    sequence=3,
                    role="user",
                    content="历史提问 2",
                ),
                Message(
                    conversation_id=conversation_id,
                    sequence=4,
                    role="assistant",
                    content="历史回答 2",
                    run_status="done",
                ),
            ])

    async with session_factory() as session:
        service = ConversationService(session)
        await service.begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content="新一轮提问",
        )

    messages = await list_messages(session_factory, conversation_id)
    assert len(messages) == 6
    assert [message.sequence for message in messages] == [1, 2, 3, 4, 5, 6]
    assert messages[4].role == "user"
    assert messages[4].content == "新一轮提问"
    assert messages[5].role == "assistant"
    assert messages[5].run_status == "pending"


# ---------------------------------------------------------------------------
# 3. 跨用户访问：拒绝执行，不新增消息
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_rejects_cross_user_access(session_factory):
    owner_id = uuid4()
    intruder_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, owner_id)
    await create_user(session_factory, intruder_id)
    await create_conversation(session_factory, conversation_id, owner_id)

    async with session_factory() as session:
        service = ConversationService(session)
        with pytest.raises(ConversationNotFoundError) as exc_info:
            await service.begin_run(
                conversation_id=conversation_id,
                user_id=intruder_id,
                content="越权请求",
            )

    assert exc_info.value.args == ("对话不存在",)
    assert await count_messages(session_factory, conversation_id) == 0


# ---------------------------------------------------------------------------
# 4. 已有 pending 消息：拒绝执行，不新增消息
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_rejects_when_pending_message_exists(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                Message(
                    conversation_id=conversation_id,
                    sequence=1,
                    role="user",
                    content="上一条提问",
                )
            )
            session.add(
                Message(
                    conversation_id=conversation_id,
                    sequence=2,
                    role="assistant",
                    content=None,
                    run_status="pending",
                )
            )

    async with session_factory() as session:
        service = ConversationService(session)
        with pytest.raises(ConversationBusyError):
            await service.begin_run(
                conversation_id=conversation_id,
                user_id=user_id,
                content="新的提问",
            )

    messages = await list_messages(session_factory, conversation_id)
    assert len(messages) == 2
    assert [message.sequence for message in messages] == [1, 2]


# ---------------------------------------------------------------------------
# 5. 同会话两个并发请求：只有一个获得执行资格
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_same_conversation_concurrent_only_one_succeeds():
    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    conversation_id = uuid4()

    # A 取得会话行锁后暂停；B 记录开始加锁的时机
    a_locked = asyncio.Event()
    release_a = asyncio.Event()
    b_attempting = asyncio.Event()
    running_tasks: list[asyncio.Task] = []

    class PausedSession(AsyncSession):
        async def scalar(self, statement, params=None, **kwargs):
            result = await super().scalar(
                statement, params=params, **kwargs
            )
            # begin_run 的第一个 scalar 是 SELECT ... FOR UPDATE
            if not a_locked.is_set():
                a_locked.set()
                await release_a.wait()
            return result

    class SignalingSession(AsyncSession):
        async def scalar(self, statement, params=None, **kwargs):
            if not b_attempting.is_set():
                b_attempting.set()
            return await super().scalar(
                statement, params=params, **kwargs
            )

    async def begin_run(session_class):
        session_factory = async_sessionmaker(
            engine,
            class_=session_class,
            expire_on_commit=False,
        )
        async with session_factory() as session:
            return await ConversationService(session).begin_run(
                conversation_id=conversation_id,
                user_id=user_id,
                content="并发提问",
            )

    try:
        async with factory() as session:
            async with session.begin():
                session.add(
                    User(
                        id=user_id,
                        display_name="并发测试用户",
                        email=f"beginrun-{user_id.hex}@example.com",
                        password_hash="test-only",
                        timezone="UTC",
                    )
                )
                await session.flush()
                session.add(
                    Conversation(
                        id=conversation_id,
                        user_id=user_id,
                        title="并发测试会话",
                    )
                )

        task_a = asyncio.create_task(begin_run(PausedSession))
        running_tasks.append(task_a)
        await asyncio.wait_for(a_locked.wait(), timeout=5)

        task_b = asyncio.create_task(begin_run(SignalingSession))
        running_tasks.append(task_b)
        await asyncio.wait_for(b_attempting.wait(), timeout=5)

        # 给 B 时间进入行锁等待队列；此时它不应提前完成
        await asyncio.sleep(0.2)
        if task_b.done():
            error = task_b.exception()
            if error is not None:
                raise error
            pytest.fail("请求 B 在 A 释放锁之前就完成了")

        release_a.set()
        results = await asyncio.wait_for(
            asyncio.gather(task_a, task_b, return_exceptions=True),
            timeout=10,
        )

        assert not isinstance(results[0], BaseException), results[0]
        assert isinstance(results[1], ConversationBusyError), results[1]

        assert await count_messages(factory, conversation_id) == 2
    finally:
        release_a.set()
        for task in running_tasks:
            if not task.done():
                task.cancel()
        if running_tasks:
            await asyncio.gather(*running_tasks, return_exceptions=True)

        async with factory() as session:
            async with session.begin():
                await session.execute(
                    delete(Message).where(
                        Message.conversation_id == conversation_id
                    )
                )
                await session.execute(
                    delete(Conversation).where(Conversation.id == conversation_id)
                )
                await session.execute(
                    delete(User).where(User.id == user_id)
                )
        await engine.dispose()


# ---------------------------------------------------------------------------
# 6. 不同会话并发请求：均可获得执行资格
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_different_conversations_concurrent_all_succeed():
    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = uuid4()
    conversation_ids = [uuid4(), uuid4()]

    async def begin_run(conversation_id):
        async with factory() as session:
            return await ConversationService(session).begin_run(
                conversation_id=conversation_id,
                user_id=user_id,
                content="并发提问",
            )

    try:
        async with factory() as session:
            async with session.begin():
                session.add(
                    User(
                        id=user_id,
                        display_name="并发测试用户",
                        email=f"beginrun-{user_id.hex}@example.com",
                        password_hash="test-only",
                        timezone="UTC",
                    )
                )
                await session.flush()
                for conversation_id in conversation_ids:
                    session.add(
                        Conversation(
                            id=conversation_id,
                            user_id=user_id,
                            title="并发测试会话",
                        )
                    )

        results = await asyncio.wait_for(
            asyncio.gather(*(begin_run(cid) for cid in conversation_ids)),
            timeout=10,
        )

        assert len(results) == 2
        assert all(
            not isinstance(result, BaseException) for result in results
        )
        assert {result.conversation_id for result in results} == set(
            conversation_ids
        )
        assert results[0].run_id != results[1].run_id

        for conversation_id in conversation_ids:
            assert await count_messages(factory, conversation_id) == 2
    finally:
        async with factory() as session:
            async with session.begin():
                await session.execute(
                    delete(Message).where(
                        Message.conversation_id.in_(conversation_ids)
                    )
                )
                await session.execute(
                    delete(Conversation).where(
                        Conversation.id.in_(conversation_ids)
                    )
                )
                await session.execute(
                    delete(User).where(User.id == user_id)
                )
        await engine.dispose()


# ---------------------------------------------------------------------------
# 7. 第二条消息写入失败：整个事务回滚
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_second_message_failure_rolls_back_all(
    session_factory,
    monkeypatch,
):
    user_id = uuid4()
    conversation_id = uuid4()
    old_time = datetime(2020, 1, 1, tzinfo=timezone.utc)
    await create_user(session_factory, user_id)
    await create_conversation(
        session_factory, conversation_id, user_id, updated_at=old_time
    )

    async with session_factory() as session:
        async with session.begin():
            conversation = await session.get(Conversation, conversation_id)
            updated_at_before = conversation.updated_at

    async with session_factory() as session:
        service = ConversationService(session)
        original_add = service.message_repository.add
        add_calls = 0

        def failing_add(message: Message) -> Message:
            nonlocal add_calls
            add_calls += 1
            if add_calls == 2:
                raise RuntimeError("第二条消息写入失败")
            return original_add(message)

        monkeypatch.setattr(service.message_repository, "add", failing_add)

        with pytest.raises(RuntimeError, match="第二条消息写入失败"):
            await service.begin_run(
                conversation_id=conversation_id,
                user_id=user_id,
                content="会失败的请求",
            )

    assert add_calls == 2
    assert await count_messages(session_factory, conversation_id) == 0

    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        assert conversation.updated_at == updated_at_before


# ---------------------------------------------------------------------------
# 8. 运行身份关联：两条消息的 run_id 一致
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_links_both_messages_to_same_run_id(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    await create_user(session_factory, user_id)
    await create_conversation(session_factory, conversation_id, user_id)

    async with session_factory() as session:
        service = ConversationService(session)
        result = await service.begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content="关联 run_id",
        )

    messages = await list_messages(session_factory, conversation_id)
    assert len(messages) == 2
    assert result.run_id is not None
    assert all(message.run_id == result.run_id for message in messages)
    assert result.user_message_id == messages[0].id
    assert result.assistant_message_id == messages[1].id
    assert result.user_message_sequence == messages[0].sequence


# ---------------------------------------------------------------------------
# 9. 会话活动时间：updated_at 正确更新
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_begin_run_updates_conversation_updated_at(session_factory):
    user_id = uuid4()
    conversation_id = uuid4()
    old_time = datetime(2020, 1, 1, tzinfo=timezone.utc)
    await create_user(session_factory, user_id)
    await create_conversation(
        session_factory, conversation_id, user_id, updated_at=old_time
    )

    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        assert conversation.updated_at == old_time

    async with session_factory() as session:
        service = ConversationService(session)
        await service.begin_run(
            conversation_id=conversation_id,
            user_id=user_id,
            content="触发时间更新",
        )

    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)

    assert conversation.updated_at > old_time
    assert conversation.updated_at.tzinfo is not None
