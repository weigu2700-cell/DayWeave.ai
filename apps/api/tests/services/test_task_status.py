import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_scheduling_service, build_task_service
from app.core.config import settings
from app.core.exceptions import ScheduleConflictError
from app.infrastructure.database.models import Task, TaskTimeBlock, User


def now() -> datetime:
    return datetime.now(timezone.utc)


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[
    async_sessionmaker[AsyncSession]
]:
    url = make_url(settings.database_url)
    if url.database != "dayweave_test":
        raise RuntimeError("测试必须使用 dayweave_test 数据库")

    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield factory
            finally:
                if outer.is_active:
                    await outer.rollback()
    finally:
        await engine.dispose()


async def create_user_and_task(
    factory: async_sessionmaker[AsyncSession],
    task_status: str = "pending",
    with_blocks: bool = False,
) -> tuple[UUID, UUID, list[TaskTimeBlock]]:
    user_id, task_id = uuid4(), uuid4()
    blocks: list[TaskTimeBlock] = []

    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="状态变更测试用户",
                    email=f"test-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )
            await session.flush()
            session.add(
                Task(
                    id=task_id,
                    user_id=user_id,
                    title="状态变更测试任务",
                    estimated_minutes=60,
                    priority=2,
                    allow_split=False,
                    status=task_status,
                )
            )
            await session.flush()

            if with_blocks:
                t = now()
                specs = [
                    ("scheduled", t - timedelta(hours=2), t - timedelta(hours=1)),
                    ("scheduled", t + timedelta(hours=1), t + timedelta(hours=2)),
                    ("completed", t - timedelta(hours=2), t - timedelta(hours=1)),
                    ("cancelled", t + timedelta(hours=3), t + timedelta(hours=4)),
                ]
                blocks = [
                    TaskTimeBlock(
                        id=uuid4(),
                        task_id=task_id,
                        start_at=start,
                        end_at=end,
                        status=status,
                    )
                    for status, start, end in specs
                ]
                session.add_all(blocks)

    return user_id, task_id, blocks


async def get_task_status(
    factory: async_sessionmaker[AsyncSession], task_id: UUID
) -> str:
    async with factory() as session:
        task = await session.get(Task, task_id)
        assert task is not None
        return task.status


async def get_block_statuses(
    factory: async_sessionmaker[AsyncSession], task_id: UUID
) -> dict[UUID, str]:
    async with factory() as session:
        rows = (
            await session.scalars(
                select(TaskTimeBlock).where(
                    TaskTimeBlock.task_id == task_id
                )
            )
        ).all()
        return {block.id: block.status for block in rows}


# 1. 完成 pending 任务
@pytest.mark.asyncio
async def test_complete_pending_task(session_factory):
    user_id, task_id, _ = await create_user_and_task(session_factory)

    async with session_factory() as session:
        result = await build_task_service(session).change_task_status(
            task_id, user_id, "completed"
        )

    assert result.status == "completed"
    assert await get_task_status(session_factory, task_id) == "completed"


# 2. 取消 pending 任务
@pytest.mark.asyncio
async def test_cancel_pending_task(session_factory):
    user_id, task_id, _ = await create_user_and_task(session_factory)

    async with session_factory() as session:
        result = await build_task_service(session).change_task_status(
            task_id, user_id, "cancelled"
        )

    assert result.status == "cancelled"
    assert await get_task_status(session_factory, task_id) == "cancelled"


# 3. 完成后未来时间块变为 cancelled
@pytest.mark.asyncio
async def test_complete_cancels_future_blocks(session_factory):
    user_id, task_id, blocks = await create_user_and_task(
        session_factory, with_blocks=True
    )

    async with session_factory() as session:
        await build_task_service(session).change_task_status(
            task_id, user_id, "completed"
        )

    statuses = await get_block_statuses(session_factory, task_id)
    assert statuses[blocks[0].id] == "scheduled"  # 已结束仍 scheduled：保留
    assert statuses[blocks[1].id] == "cancelled"  # 未来：取消
    assert statuses[blocks[2].id] == "completed"  # 已完成：保留
    assert statuses[blocks[3].id] == "cancelled"  # 已取消：不变


# 4. 取消后未来时间块变为 cancelled
@pytest.mark.asyncio
async def test_cancel_cancels_future_blocks(session_factory):
    user_id, task_id, blocks = await create_user_and_task(
        session_factory, with_blocks=True
    )

    async with session_factory() as session:
        await build_task_service(session).change_task_status(
            task_id, user_id, "cancelled"
        )

    statuses = await get_block_statuses(session_factory, task_id)
    assert statuses[blocks[0].id] == "cancelled"  # 已结束仍 scheduled：取消
    assert statuses[blocks[1].id] == "cancelled"  # 未来：取消
    assert statuses[blocks[2].id] == "completed"  # 已完成：保留
    assert statuses[blocks[3].id] == "cancelled"  # 已取消：不变


# 5. 对 completed 任务再次完成：幂等
@pytest.mark.asyncio
async def test_complete_completed_task_is_idempotent(session_factory):
    user_id, task_id, blocks = await create_user_and_task(
        session_factory, task_status="completed", with_blocks=True
    )
    before = await get_block_statuses(session_factory, task_id)

    async with session_factory() as session:
        result = await build_task_service(session).change_task_status(
            task_id, user_id, "completed"
        )

    assert result.status == "completed"
    assert await get_block_statuses(session_factory, task_id) == before


# 6. 对 cancelled 任务执行完成：409
@pytest.mark.asyncio
async def test_complete_cancelled_task_conflict(session_factory):
    user_id, task_id, _ = await create_user_and_task(
        session_factory, task_status="cancelled"
    )

    async with session_factory() as session:
        with pytest.raises(ScheduleConflictError):
            await build_task_service(session).change_task_status(
                task_id, user_id, "completed"
            )

    assert await get_task_status(session_factory, task_id) == "cancelled"


# 7. 自动排程与完成任务并发：不得产生已完成任务的新未来排程
@pytest.mark.asyncio
async def test_concurrent_schedule_and_complete():
    url = make_url(settings.database_url)
    if url.database != "dayweave_test":
        raise RuntimeError("并发测试必须使用 dayweave_test 数据库")

    engine = create_async_engine(
        url, isolation_level="READ COMMITTED"
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    user_id, task_id = uuid4(), uuid4()
    a_locked = asyncio.Event()
    release_a = asyncio.Event()
    tasks: list[asyncio.Task] = []

    try:
        async with factory() as session:
            async with session.begin():
                session.add(
                    User(
                        id=user_id,
                        display_name="并发测试用户",
                        email=f"test-{user_id.hex}@example.com",
                        password_hash="test-only",
                        timezone="UTC",
                    )
                )
                await session.flush()
                session.add(
                    Task(
                        id=task_id,
                        user_id=user_id,
                        title="并发测试任务",
                        estimated_minutes=60,
                        priority=2,
                        allow_split=False,
                        status="pending",
                    )
                )

        class PausedSession(AsyncSession):
            async def scalar(self, statement, params=None, **kwargs):
                result = await super().scalar(
                    statement, params=params, **kwargs
                )
                if not a_locked.is_set():
                    a_locked.set()
                    await release_a.wait()
                return result

        async def complete():
            paused_factory = async_sessionmaker(
                engine,
                class_=PausedSession,
                expire_on_commit=False,
            )
            async with paused_factory() as session:
                return await build_task_service(session).change_task_status(
                    task_id, user_id, "completed"
                )

        async def schedule():
            async with factory() as session:
                return await build_scheduling_service(session).schedule_task(
                    task_id=task_id,
                    user_id=user_id,
                    window_start=now() + timedelta(hours=1),
                    window_end=now() + timedelta(hours=5),
                )

        complete_task = asyncio.create_task(complete())
        tasks.append(complete_task)
        await asyncio.wait_for(a_locked.wait(), timeout=5)

        schedule_task = asyncio.create_task(schedule())
        tasks.append(schedule_task)
        await asyncio.sleep(0.3)
        assert not schedule_task.done(), "排程未等待用户行锁"

        release_a.set()
        results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=10,
        )

        assert not isinstance(results[0], BaseException), results[0]
        assert results[0].status == "completed"

        # 完成任务先拿到用户行锁，排程随后看到 completed 状态并被拒绝
        assert isinstance(results[1], ScheduleConflictError), results[1]

        # 最终不得残留已完成任务的新未来排程
        async with factory() as session:
            remaining = (
                await session.scalars(
                    select(TaskTimeBlock).where(
                        TaskTimeBlock.task_id == task_id,
                        TaskTimeBlock.status == "scheduled",
                        TaskTimeBlock.start_at > now(),
                    )
                )
            ).all()
            assert remaining == []
    finally:
        release_a.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        try:
            async with factory() as session:
                async with session.begin():
                    await session.execute(
                        delete(TaskTimeBlock).where(
                            TaskTimeBlock.task_id == task_id
                        )
                    )
                    await session.execute(
                        delete(Task).where(Task.id == task_id)
                    )
                    await session.execute(
                        delete(User).where(User.id == user_id)
                    )
        finally:
            await engine.dispose()
