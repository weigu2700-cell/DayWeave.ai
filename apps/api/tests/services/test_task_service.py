from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bootstrap.composition import build_task_service
from app.core.exceptions import InvalidTaskTimeError, TaskNotFoundError
from app.infrastructure.database.models import Task, User
from app.modules.tasks.application.task_schemas import TaskCreate


def dt(hour: int) -> datetime:
    return datetime(2026, 11, 23, hour, tzinfo=timezone.utc)


async def create_user(
    factory: async_sessionmaker[AsyncSession], user_id: UUID
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="任务服务测试用户",
                    email=f"test-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


def task_data(**overrides) -> TaskCreate:
    payload = {
        "title": "准备技术面试",
        "estimated_minutes": 90,
        "priority": 2,
        "allow_split": False,
    }
    payload.update(overrides)
    return TaskCreate.model_validate(payload)


# ---- create_task ----

@pytest.mark.asyncio
async def test_create_task_success(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        task = await build_task_service(session).create_task(
            data=task_data(
                earliest_start_at=dt(9),
                deadline_at=dt(16),
            ),
            user_id=user_id,
        )

    assert task.id is not None
    assert task.user_id == user_id
    assert task.title == "准备技术面试"
    assert task.estimated_minutes == 90
    assert task.status == "pending"

    async with session_factory() as session:
        saved = await session.get(Task, task.id)
        assert saved is not None
        assert saved.title == task.title


@pytest.mark.asyncio
async def test_create_task_deadline_not_after_earliest(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        with pytest.raises(InvalidTaskTimeError, match="截止时间"):
            await build_task_service(session).create_task(
                data=task_data(
                    earliest_start_at=dt(11),
                    deadline_at=dt(10),
                ),
                user_id=user_id,
            )


@pytest.mark.asyncio
async def test_create_task_preferred_not_after_earliest(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        with pytest.raises(InvalidTaskTimeError, match="期望完成时间"):
            await build_task_service(session).create_task(
                data=task_data(
                    earliest_start_at=dt(11),
                    preferred_end_at=dt(10),
                ),
                user_id=user_id,
            )


# ---- query_task ----

@pytest.mark.asyncio
async def test_query_task_success(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        created = await build_task_service(session).create_task(
            data=task_data(), user_id=user_id
        )

    async with session_factory() as session:
        found = await build_task_service(session).query_task(
            task_id=created.id, user_id=user_id
        )
        assert found.id == created.id


@pytest.mark.asyncio
async def test_query_task_not_found(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        with pytest.raises(TaskNotFoundError):
            await build_task_service(session).query_task(
                task_id=uuid4(), user_id=user_id
            )


@pytest.mark.asyncio
async def test_query_task_other_user_rejected(session_factory):
    user_a, user_b = uuid4(), uuid4()
    await create_user(session_factory, user_a)
    await create_user(session_factory, user_b)

    async with session_factory() as session:
        created = await build_task_service(session).create_task(
            data=task_data(), user_id=user_a
        )

    async with session_factory() as session:
        with pytest.raises(TaskNotFoundError):
            await build_task_service(session).query_task(
                task_id=created.id, user_id=user_b
            )


# ---- list_tasks ----

@pytest.mark.asyncio
async def test_list_tasks_only_returns_own_tasks(session_factory):
    user_a, user_b = uuid4(), uuid4()
    await create_user(session_factory, user_a)
    await create_user(session_factory, user_b)

    async with session_factory() as session:
        service = build_task_service(session)
        await service.create_task(data=task_data(title="A1"), user_id=user_a)
        await service.create_task(data=task_data(title="A2"), user_id=user_a)
        await service.create_task(data=task_data(title="B1"), user_id=user_b)

    async with session_factory() as session:
        tasks = await build_task_service(session).list_tasks(user_a)

    assert len(tasks) == 2
    assert {task.title for task in tasks} == {"A1", "A2"}
