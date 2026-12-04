from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bootstrap.composition import build_agenda_service
from app.infrastructure.database.models import (
    CalendarEvent,
    Task,
    TaskTimeBlock,
    User,
)


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 23, hour, minute, tzinfo=timezone.utc)


async def create_user(
    factory: async_sessionmaker[AsyncSession], user_id: UUID
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="日程服务测试用户",
                    email=f"test-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


async def create_task(
    factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    status: str = "pending",
) -> UUID:
    task_id = uuid4()
    async with factory() as session:
        async with session.begin():
            session.add(
                Task(
                    id=task_id,
                    user_id=user_id,
                    title="任务标题",
                    estimated_minutes=60,
                    priority=2,
                    allow_split=False,
                    status=status,
                )
            )
    return task_id


@pytest.mark.asyncio
async def test_list_agenda_merges_and_sorts(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)
    task_id = await create_task(session_factory, user_id)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                TaskTimeBlock(
                    id=uuid4(),
                    task_id=task_id,
                    start_at=dt(11),
                    end_at=dt(12),
                    status="scheduled",
                )
            )
            session.add(
                CalendarEvent(
                    id=uuid4(),
                    user_id=user_id,
                    title="早会",
                    start_at=dt(9),
                    end_at=dt(9, 30),
                    is_deleted=False,
                )
            )

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_id, dt(8), dt(18)
        )

    assert [(item.start_time, item.title) for item in items] == [
        (dt(9), "早会"),
        (dt(11), "任务标题"),
    ]


@pytest.mark.asyncio
async def test_list_agenda_fills_task_fields(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)
    task_id = await create_task(session_factory, user_id, status="in_progress")

    async with session_factory() as session:
        async with session.begin():
            session.add(
                TaskTimeBlock(
                    id=uuid4(),
                    task_id=task_id,
                    start_at=dt(10),
                    end_at=dt(11),
                    status="scheduled",
                )
            )

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_id, dt(8), dt(18)
        )

    assert len(items) == 1
    assert items[0].type == "task_block"
    assert items[0].task_id == task_id
    assert items[0].task_status == "in_progress"


@pytest.mark.asyncio
async def test_calendar_event_has_null_task_fields(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                CalendarEvent(
                    id=uuid4(),
                    user_id=user_id,
                    title="周会",
                    start_at=dt(14),
                    end_at=dt(15),
                    is_deleted=False,
                )
            )

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_id, dt(8), dt(18)
        )

    assert len(items) == 1
    assert items[0].type == "calendar_event"
    assert items[0].task_id is None
    assert items[0].task_status is None


@pytest.mark.asyncio
async def test_list_agenda_empty(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_id, dt(8), dt(18)
        )

    assert items == []


@pytest.mark.asyncio
async def test_list_agenda_tie_break_by_type_and_id(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)
    task_id = await create_task(session_factory, user_id)

    block_id, event_id = uuid4(), uuid4()
    async with session_factory() as session:
        async with session.begin():
            session.add(
                TaskTimeBlock(
                    id=block_id,
                    task_id=task_id,
                    start_at=dt(10),
                    end_at=dt(11),
                    status="scheduled",
                )
            )
            session.add(
                CalendarEvent(
                    id=event_id,
                    user_id=user_id,
                    title="同时段会议",
                    start_at=dt(10),
                    end_at=dt(11),
                    is_deleted=False,
                )
            )

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_id, dt(8), dt(18)
        )

    assert [item.type for item in items] == [
        "calendar_event",
        "task_block",
    ]


@pytest.mark.asyncio
async def test_list_agenda_user_isolation(session_factory):
    user_a, user_b = uuid4(), uuid4()
    await create_user(session_factory, user_a)
    await create_user(session_factory, user_b)
    task_id = await create_task(session_factory, user_b)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                CalendarEvent(
                    id=uuid4(),
                    user_id=user_b,
                    title="B 的会议",
                    start_at=dt(10),
                    end_at=dt(11),
                    is_deleted=False,
                )
            )
            session.add(
                TaskTimeBlock(
                    id=uuid4(),
                    task_id=task_id,
                    start_at=dt(12),
                    end_at=dt(13),
                    status="scheduled",
                )
            )

    async with session_factory() as session:
        items = await build_agenda_service(session).list_agenda(
            user_a, dt(8), dt(18)
        )

    assert items == []
