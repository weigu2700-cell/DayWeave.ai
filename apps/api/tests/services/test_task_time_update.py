from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bootstrap.composition import build_task_service
from app.core.exceptions import ScheduleConflictError
from app.infrastructure.database.models import Task, TaskTimeBlock, User
from app.modules.tasks.application.task_schemas import TaskConstraintsUpdateRequest

# 全部时间块放在明天，确保不会被“已有历史排程”规则拦截
ANCHOR = (
    datetime.now(timezone.utc).replace(
        minute=0, second=0, microsecond=0
    )
    + timedelta(days=1)
)


def dt(hour: int = 0, minute: int = 0) -> datetime:
    return ANCHOR + timedelta(hours=hour, minutes=minute)


async def create_context(
    factory: async_sessionmaker[AsyncSession],
    *,
    preferred_end_at: datetime | None = None,
    extra_completed_block: bool = False,
    extra_cancelled_block: bool = False,
) -> tuple[UUID, UUID, UUID]:
    user_id, task_id = uuid4(), uuid4()
    block_id = uuid4()

    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="时间更新测试用户",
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
                    title="时间更新测试任务",
                    estimated_minutes=60,
                    priority=2,
                    allow_split=False,
                    status="pending",
                    earliest_start_at=dt(0),
                    preferred_end_at=preferred_end_at,
                    deadline_at=dt(9),
                )
            )
            await session.flush()
            session.add(
                TaskTimeBlock(
                    id=block_id,
                    task_id=task_id,
                    start_at=dt(1),
                    end_at=dt(2),
                    status="scheduled",
                )
            )
            if extra_completed_block:
                session.add(
                    TaskTimeBlock(
                        id=uuid4(),
                        task_id=task_id,
                        start_at=dt(3),
                        end_at=dt(3, 30),
                        status="completed",
                    )
                )
            if extra_cancelled_block:
                session.add(
                    TaskTimeBlock(
                        id=uuid4(),
                        task_id=task_id,
                        start_at=dt(4),
                        end_at=dt(4, 30),
                        status="cancelled",
                    )
                )
    return user_id, task_id, block_id


async def call_update(
    factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    task_id: UUID,
    payload: dict,
):
    data = TaskConstraintsUpdateRequest.model_validate(payload)
    async with factory() as session:
        return await build_task_service(session).update_task_constraints(
            task_id, user_id, data
        )


async def block_states(
    factory: async_sessionmaker[AsyncSession], task_id: UUID
) -> list[tuple[UUID, str]]:
    async with factory() as session:
        rows = (
            await session.scalars(
                select(TaskTimeBlock).where(
                    TaskTimeBlock.task_id == task_id
                )
            )
        ).all()
        return [(block.id, block.status) for block in rows]


@pytest.mark.asyncio
async def test_noop_update_returns_task(session_factory):
    user_id, task_id, block_id = await create_context(session_factory)

    result = await call_update(
        session_factory, user_id, task_id, {"deadline_at": dt(9)}
    )

    assert result.task.id == task_id
    assert result.schedule_invalidated is False
    assert result.cancelled_block_ids == []
    assert await block_states(session_factory, task_id) == [
        (block_id, "scheduled")
    ]


@pytest.mark.asyncio
async def test_preferred_end_change_does_not_reschedule(session_factory):
    user_id, task_id, block_id = await create_context(
        session_factory, preferred_end_at=dt(3)
    )

    result = await call_update(
        session_factory,
        user_id,
        task_id,
        {"preferred_end_at": dt(4)},
    )

    assert result.task.preferred_end_at == dt(4)
    assert result.schedule_invalidated is False
    assert await block_states(session_factory, task_id) == [
        (block_id, "scheduled")
    ]


@pytest.mark.asyncio
async def test_shrinking_deadline_invalidates_schedule(session_factory):
    user_id, task_id, old_block_id = await create_context(session_factory)

    result = await call_update(
        session_factory, user_id, task_id, {"deadline_at": dt(1, 30)}
    )

    assert result.task.deadline_at == dt(1, 30)
    assert result.schedule_invalidated is True
    assert result.cancelled_block_ids == [old_block_id]

    states = dict(await block_states(session_factory, task_id))
    assert states[old_block_id] == "cancelled"
    assert not any(status == "scheduled" for status in states.values())


@pytest.mark.asyncio
async def test_estimated_minutes_change_invalidates_schedule(session_factory):
    user_id, task_id, old_block_id = await create_context(session_factory)

    result = await call_update(
        session_factory, user_id, task_id, {"estimated_minutes": 90}
    )

    assert result.schedule_invalidated is True
    states = dict(await block_states(session_factory, task_id))
    assert states[old_block_id] == "cancelled"
    assert not any(status == "scheduled" for status in states.values())


@pytest.mark.asyncio
async def test_completed_block_blocks_hard_change(session_factory):
    user_id, task_id, _ = await create_context(
        session_factory, extra_completed_block=True
    )

    with pytest.raises(ScheduleConflictError, match="历史排程"):
        await call_update(
            session_factory,
            user_id,
            task_id,
            {"estimated_minutes": 90},
        )


@pytest.mark.asyncio
async def test_cancelled_blocks_do_not_block_hard_change(session_factory):
    user_id, task_id, old_block_id = await create_context(
        session_factory, extra_cancelled_block=True
    )

    result = await call_update(
        session_factory, user_id, task_id, {"deadline_at": dt(1, 30)}
    )

    assert result.schedule_invalidated is True
    states = dict(await block_states(session_factory, task_id))
    assert states[old_block_id] == "cancelled"
    assert not any(status == "scheduled" for status in states.values())


@pytest.mark.asyncio
async def test_completed_task_rejected(session_factory):
    user_id, task_id, _ = await create_context(session_factory)

    async with session_factory() as session:
        async with session.begin():
            task = await session.get(Task, task_id)
            task.status = "completed"

    with pytest.raises(ScheduleConflictError, match="不允许编辑"):
        await call_update(
            session_factory,
            user_id,
            task_id,
            {"estimated_minutes": 90},
        )
