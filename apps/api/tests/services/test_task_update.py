from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_task_service
from app.core.config import settings
from app.core.exceptions import ScheduleConflictError
from app.infrastructure.database.models import Task, User
from app.modules.tasks.application.task_schemas import TaskUpdateRequest


def now() -> datetime:
    return datetime.now(timezone.utc)


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[
    async_sessionmaker[AsyncSession]
]:
    url = settings.database_url
    if "dayweave_test" not in url:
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


@pytest_asyncio.fixture
async def task_ctx(session_factory) -> tuple[UUID, UUID, datetime]:
    user_id, task_id = uuid4(), uuid4()
    earliest = now().replace(microsecond=0)
    preferred = earliest + timedelta(hours=2)
    deadline = earliest + timedelta(hours=4)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="更新测试用户",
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
                    title="原始标题",
                    estimated_minutes=90,
                    priority=2,
                    allow_split=False,
                    status="pending",
                    earliest_start_at=earliest,
                    preferred_end_at=preferred,
                    deadline_at=deadline,
                )
            )
    return user_id, task_id, earliest


async def update(
    factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    task_id: UUID,
    payload: dict,
) -> Task:
    data = TaskUpdateRequest.model_validate(payload)
    async with factory() as session:
        return await build_task_service(session).update_task_info(
            task_id, user_id, data
        )


async def reload_task(
    factory: async_sessionmaker[AsyncSession], task_id: UUID
) -> Task:
    async with factory() as session:
        task = await session.get(Task, task_id)
        assert task is not None
        return task


# 1. 只修改预计时长为 120
@pytest.mark.asyncio
async def test_update_estimated_minutes_only(session_factory, task_ctx):
    user_id, task_id, _ = task_ctx
    result = await update(
        session_factory, user_id, task_id, {"estimated_minutes": 120}
    )
    assert result.estimated_minutes == 120
    assert result.title == "原始标题"
    assert (await reload_task(session_factory, task_id)).estimated_minutes == 120


# 2. 预计时长为 0
@pytest.mark.asyncio
async def test_update_estimated_minutes_zero_rejected(task_ctx):
    with pytest.raises(ValidationError):
        TaskUpdateRequest.model_validate({"estimated_minutes": 0})


# 3. 显式清空截止时间
@pytest.mark.asyncio
async def test_clear_deadline(session_factory, task_ctx):
    user_id, task_id, _ = task_ctx
    result = await update(
        session_factory, user_id, task_id, {"deadline_at": None}
    )
    assert result.deadline_at is None
    assert (await reload_task(session_factory, task_id)).deadline_at is None


# 4. 只修改最早开始时间，但晚于原有截止时间
@pytest.mark.asyncio
async def test_earliest_later_than_existing_deadline_rejected(
    session_factory, task_ctx
):
    user_id, task_id, _ = task_ctx
    with pytest.raises(ScheduleConflictError):
        await update(
            session_factory,
            user_id,
            task_id,
            {"earliest_start_at": now() + timedelta(hours=10)},
        )


# 5. 同时修改两个时间，最终区间合法
@pytest.mark.asyncio
async def test_update_both_times_valid(session_factory, task_ctx):
    user_id, task_id, _ = task_ctx
    start = now() + timedelta(hours=1)
    deadline = now() + timedelta(hours=8)
    result = await update(
        session_factory,
        user_id,
        task_id,
        {"earliest_start_at": start, "deadline_at": deadline},
    )
    assert result.earliest_start_at == start
    assert result.deadline_at == deadline


# 6. 传入不带时区的时间
@pytest.mark.asyncio
async def test_naive_datetime_rejected():
    with pytest.raises(ValidationError):
        TaskUpdateRequest.model_validate(
            {"earliest_start_at": datetime(2026, 11, 24, 10, 0)}
        )


# 7. 传入 status 等无关字段
@pytest.mark.asyncio
async def test_extra_field_rejected():
    with pytest.raises(ValidationError):
        TaskUpdateRequest.model_validate({"status": "completed"})
    with pytest.raises(ValidationError):
        TaskUpdateRequest.model_validate(
            {"estimated_minutes": 120, "status": "completed"}
        )
