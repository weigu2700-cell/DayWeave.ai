
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_scheduling_service
from app.core.config import settings
from app.core.exceptions import TaskNotFoundError
from app.infrastructure.database.models import (
    User,
    Task,
    CalendarEvent,
    TaskTimeBlock,
)


# --------------------------------------------------
# 测试工具
# --------------------------------------------------

def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 23,
        hour, minute,
        tzinfo=timezone.utc,
    )


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[
    async_sessionmaker[AsyncSession]
]:
    database_url = make_url(settings.database_url)

    # 防止误操作开发库或生产库
    if database_url.database != "dayweave_test":
        raise RuntimeError(
            "测试必须使用 dayweave_test 数据库"
        )

    engine = create_async_engine(database_url)

    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()

            factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )

            try:
                yield factory
            finally:
                if outer_transaction.is_active:
                    await outer_transaction.rollback()
    finally:
        await engine.dispose()


async def create_test_task(
    factory: async_sessionmaker[AsyncSession],
    *,
    estimated_minutes: int = 90,
    earliest_start_at: datetime | None = None,
    deadline_at: datetime | None = None,
    task_status: str = "pending",
    events: list[tuple[datetime, datetime]] | None = None,
) -> tuple[UUID, UUID]:

    user_id = uuid4()
    task_id = uuid4()

    async with factory() as session:
        async with session.begin():
            user = User(
                id=user_id,
                display_name="排程测试用户",
                email=f"test-{user_id.hex}@example.com",
                password_hash="test-only-not-real-hash",
                timezone="UTC",
            )

            session.add(user)
            await session.flush()

            task = Task(
                id=task_id,
                user_id=user_id,
                title="准备技术面试",
                estimated_minutes=estimated_minutes,
                earliest_start_at=earliest_start_at,
                deadline_at=deadline_at,
                priority=2,
                allow_split=False,
                status=task_status,
            )

            session.add(task)
            await session.flush()

            for start, end in events or []:
                session.add(
                    CalendarEvent(
                        id=uuid4(),
                        user_id=user_id,
                        title="已有会议",
                        start_at=start,
                        end_at=end,
                        is_deleted=False,
                    )
                )

    return user_id, task_id


async def count_scheduled_blocks(
    factory: async_sessionmaker[AsyncSession],
    task_id: UUID,
) -> int:
    async with factory() as session:
        stmt = select(func.count()).select_from(
            TaskTimeBlock
        ).where(
            TaskTimeBlock.task_id == task_id,
            TaskTimeBlock.status == "scheduled",
        )

        return await session.scalar(stmt) or 0


# --------------------------------------------------
# SCH-01：正常排程
# --------------------------------------------------

@pytest.mark.asyncio
async def test_schedule_task_success(session_factory):
    user_id, task_id = await create_test_task(
        session_factory,
        earliest_start_at=dt(11, 30),
        deadline_at=dt(16),
    )

    async with session_factory() as session:
        service = build_scheduling_service(session)

        result = await service.schedule_task(
            task_id=task_id,
            user_id=user_id,
            window_start=dt(9),
            window_end=dt(18),
        )

    assert result is not None
    assert result.task_id == task_id
    assert result.start_at == dt(11, 30)
    assert result.end_at == dt(13)
    assert result.status == "scheduled"

    # 从数据库重新查询，而不是只检查内存对象
    async with session_factory() as session:
        saved = await session.scalar(
            select(TaskTimeBlock).where(
                TaskTimeBlock.id == result.id
            )
        )

        assert saved is not None
        assert saved.task_id == task_id
        assert saved.start_at == dt(11, 30)
        assert saved.end_at == dt(13)


# --------------------------------------------------
# SCH-02：拒绝重复排程
# --------------------------------------------------

@pytest.mark.asyncio
async def test_schedule_task_duplicate(session_factory):
    user_id, task_id = await create_test_task(
        session_factory,
        earliest_start_at=dt(11, 30),
        deadline_at=dt(16),
    )

    async with session_factory() as session:
        service = build_scheduling_service(session)
        await service.schedule_task(
            task_id, user_id, dt(9), dt(18)
        )

    async with session_factory() as session:
        service = build_scheduling_service(session)

        with pytest.raises(
            ValueError,
            match="已经存在有效排程",
        ):
            await service.schedule_task(
                task_id, user_id, dt(9), dt(18)
            )

    assert await count_scheduled_blocks(
        session_factory, task_id
    ) == 1


# --------------------------------------------------
# SCH-03：用户隔离
# --------------------------------------------------

@pytest.mark.asyncio
async def test_schedule_other_users_task(session_factory):
    user_a, task_id = await create_test_task(
        session_factory,
    )

    user_b = uuid4()

    async with session_factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_b,
                    display_name="用户 B",
                    email=f"test-{user_b.hex}@example.com",
                    password_hash="test-only-not-real-hash",
                    timezone="UTC",
                )
            )

    assert user_a != user_b

    async with session_factory() as session:
        service = build_scheduling_service(session)

        with pytest.raises(TaskNotFoundError):
            await service.schedule_task(
                task_id=task_id,
                user_id=user_b,
                window_start=dt(9),
                window_end=dt(18),
            )

    assert await count_scheduled_blocks(
        session_factory, task_id
    ) == 0


# --------------------------------------------------
# SCH-04：没有可用时间
# --------------------------------------------------

@pytest.mark.asyncio
async def test_schedule_no_available_slot(session_factory):
    user_id, task_id = await create_test_task(
        session_factory,
        events=[
            (dt(9), dt(18)),
        ],
    )

    async with session_factory() as session:
        service = build_scheduling_service(session)

        result = await service.schedule_task(
            task_id, user_id, dt(9), dt(18)
        )

    assert result is None

    assert await count_scheduled_blocks(
        session_factory, task_id
    ) == 0


# --------------------------------------------------
# SCH-05：避开 CalendarEvent
# --------------------------------------------------

@pytest.mark.asyncio
async def test_schedule_avoids_calendar_event(
    session_factory,
):
    user_id, task_id = await create_test_task(
        session_factory,
        estimated_minutes=90,
        earliest_start_at=dt(11, 30),
        deadline_at=dt(16),
        events=[
            (dt(11, 30), dt(13)),
        ],
    )

    async with session_factory() as session:
        service = build_scheduling_service(session)

        result = await service.schedule_task(
            task_id, user_id, dt(9), dt(18)
        )

    assert result is not None

    # 11:30–13:00 已经被会议占用
    # 因此必须安排到 13:00–14:30
    assert result.start_at == dt(13)
    assert result.end_at == dt(14, 30)

    assert await count_scheduled_blocks(
        session_factory, task_id
    ) == 1
