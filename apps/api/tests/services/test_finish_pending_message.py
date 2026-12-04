"""MessageRepository.finish_pending_message 验收测试。

覆盖返回约定：
1. 更新成功：返回对应的 Message ID，且所有字段正确落库
2. 状态不匹配：返回 None（run_status 不是 pending）
3. 目标不存在：返回 None
4. 会话不匹配：返回 None（归属校验由调用方负责，仓储按会话隔离）
5. run_id 不匹配：返回 None
6. role 不是 assistant：返回 None
7. 不在仓储内提交事务：未提交时变更不落库
"""

from typing import Literal
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.infrastructure.database.models import Conversation, Message, User
from app.modules.conversations.infrastructure.message_repository import (
    MessageRepository,
)

# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------

async def prepare_conversation(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[UUID, UUID]:
    """创建用户与会话，返回 (user_id, conversation_id)。"""
    user_id = uuid4()
    conversation_id = uuid4()
    async with factory() as session, session.begin():
        session.add(
            User(
                id=user_id,
                display_name="finish_pending_message 测试用户",
                email=f"finish-{user_id.hex}@example.com",
                password_hash="test-only",
                timezone="UTC",
            )
        )
        await session.flush()
        session.add(
            Conversation(
                id=conversation_id,
                user_id=user_id,
                title="finish_pending_message 测试会话",
            )
        )
    return user_id, conversation_id


async def add_message(
    factory: async_sessionmaker[AsyncSession],
    conversation_id: UUID,
    *,
    run_id: UUID,
    role: str = "assistant",
    run_status: str | None = "pending",
    sequence: int = 2,
) -> UUID:
    message_id = uuid4()
    async with factory() as session, session.begin():
        session.add(
            Message(
                id=message_id,
                conversation_id=conversation_id,
                sequence=sequence,
                role=role,
                run_status=run_status,
                run_id=run_id,
                content=None,
            )
        )
    return message_id


async def get_message(
    factory: async_sessionmaker[AsyncSession],
    message_id: UUID,
) -> Message | None:
    async with factory() as session:
        return await session.get(Message, message_id)


def finish_params(
    conversation_id: UUID,
    assistant_message_id: UUID,
    *,
    run_id: UUID,
    content: str | None = "新的回答",
    run_status: AgentRunStatus = AgentRunStatus.COMPLETED,
    stop_reason: AgentStopReason = AgentStopReason.NO_TOOL_CALLS,
    business_state: Literal[
        "not_attempted", "reported", "unknown"
    ] = "reported",
    business_result: dict[str, object] | None = None,
) -> dict:
    if business_result is None:
        business_result = {"ok": True}
    return {
        "conversation_id": conversation_id,
        "assistant_message_id": assistant_message_id,
        "run_id": run_id,
        "content": content,
        "run_status": run_status,
        "stop_reason": stop_reason,
        "business_state": business_state,
        "business_result": business_result,
    }


# ---------------------------------------------------------------------------
# 1. 更新成功：返回 Message ID，字段全部落库
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_id_and_updates_all_fields(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory, conversation_id, run_id=run_id
    )

    # 调用方负责管理事务
    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, message_id, run_id=run_id)
        )

    assert returned_id == message_id

    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.run_status == AgentRunStatus.COMPLETED.value
    assert message.stop_reason == AgentStopReason.NO_TOOL_CALLS.value
    assert message.business_state == "reported"
    assert message.business_result == {"ok": True}
    assert message.content == "新的回答"


# ---------------------------------------------------------------------------
# 2. 状态不匹配：run_status 不是 pending
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_none_on_status_mismatch(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory,
        conversation_id,
        run_id=run_id,
        run_status=AgentRunStatus.COMPLETED.value,
    )

    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, message_id, run_id=run_id)
        )

    assert returned_id is None

    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.content is None
    assert message.run_status == AgentRunStatus.COMPLETED.value


# ---------------------------------------------------------------------------
# 3. 目标不存在
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_none_when_message_missing(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)

    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, uuid4(), run_id=uuid4())
        )

    assert returned_id is None


# ---------------------------------------------------------------------------
# 4. 会话不匹配：归属校验由调用方负责，仓储仍按会话隔离
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_none_on_conversation_mismatch(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory, conversation_id, run_id=run_id
    )

    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(uuid4(), message_id, run_id=run_id)
        )

    assert returned_id is None

    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.run_status == "pending"
    assert message.content is None


# ---------------------------------------------------------------------------
# 5. run_id 不匹配
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_none_on_run_id_mismatch(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory, conversation_id, run_id=run_id
    )

    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, message_id, run_id=uuid4())
        )

    assert returned_id is None

    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.run_status == "pending"


# ---------------------------------------------------------------------------
# 6. role 不是 assistant
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_returns_none_for_non_assistant_role(
    session_factory,
):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory,
        conversation_id,
        run_id=run_id,
        role="user",
        sequence=1,
    )

    async with session_factory() as session, session.begin():
        repository = MessageRepository(session)
        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, message_id, run_id=run_id)
        )

    assert returned_id is None

    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.run_status == "pending"


# ---------------------------------------------------------------------------
# 7. 不在仓储内提交事务：未提交时变更不落库
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_finish_pending_message_does_not_commit(session_factory):
    _, conversation_id = await prepare_conversation(session_factory)
    run_id = uuid4()
    message_id = await add_message(
        session_factory, conversation_id, run_id=run_id
    )

    async with session_factory() as session:
        repository = MessageRepository(session)
        session.commit = AsyncMock()  # type: ignore[method-assign]

        returned_id = await repository.finish_pending_message(
            **finish_params(conversation_id, message_id, run_id=run_id)
        )

        # 变更在当前事务内可见，但仓储未提交
        message = await session.get(Message, message_id)
        assert message is not None
        assert message.run_status == AgentRunStatus.COMPLETED.value
        session.commit.assert_not_awaited()

    assert returned_id == message_id

    # 会话关闭且未提交 → savepoint 回滚，数据库中仍是 pending
    message = await get_message(session_factory, message_id)
    assert message is not None
    assert message.run_status == "pending"
    assert message.content is None
