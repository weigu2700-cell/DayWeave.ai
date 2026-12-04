from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.database.models import Task, TaskTimeBlock

ANCHOR = (
    datetime.now(timezone.utc).replace(
        minute=0, second=0, microsecond=0
    )
    + timedelta(days=1)
)


def dt(hour: int = 0, minute: int = 0) -> datetime:
    return ANCHOR + timedelta(hours=hour, minutes=minute)


def iso(value: datetime) -> str:
    return value.isoformat()


async def create_task_with_block(
    factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    status: str = "pending",
    completed_block: bool = False,
) -> tuple[UUID, UUID]:
    task_id, block_id = uuid4(), uuid4()
    async with factory() as session:
        async with session.begin():
            session.add(
                Task(
                    id=task_id,
                    user_id=user_id,
                    title="接口时间更新任务",
                    estimated_minutes=60,
                    priority=2,
                    allow_split=False,
                    status=status,
                    earliest_start_at=dt(0),
                    preferred_end_at=dt(3),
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
            if completed_block:
                session.add(
                    TaskTimeBlock(
                        id=uuid4(),
                        task_id=task_id,
                        start_at=dt(4),
                        end_at=dt(4, 30),
                        status="completed",
                    )
                )
    return task_id, block_id


async def block_statuses(
    factory: async_sessionmaker[AsyncSession], task_id: UUID
) -> list[str]:
    async with factory() as session:
        rows = (
            await session.scalars(
                select(TaskTimeBlock).where(
                    TaskTimeBlock.task_id == task_id
                )
            )
        ).all()
        return [block.status for block in rows]


@pytest.mark.asyncio
async def test_patch_schedule_soft_change_returns_200(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, block_id = await create_task_with_block(factory, user_id)

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/schedule",
        json={"preferred_end_at": iso(dt(4))},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["task"]["id"] == str(task_id)
    assert body["schedule_invalidated"] is False
    assert body["cancelled_block_ids"] == []
    assert await block_statuses(factory, task_id) == ["scheduled"]


@pytest.mark.asyncio
async def test_patch_schedule_hard_change_reschedules(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, block_id = await create_task_with_block(factory, user_id)

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/schedule",
        json={
            "preferred_end_at": iso(dt(1)),
            "deadline_at": iso(dt(1, 30)),
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["schedule_invalidated"] is True
    assert str(block_id) in body["cancelled_block_ids"]
    statuses = await block_statuses(factory, task_id)
    assert statuses.count("cancelled") == 1
    assert statuses.count("scheduled") == 0


@pytest.mark.asyncio
async def test_patch_schedule_with_completed_block_returns_409(
    api_client_ctx,
):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(
        factory, user_id, completed_block=True
    )

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/schedule",
        json={"estimated_minutes": 90},
    )

    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_patch_schedule_completed_task_returns_409(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(
        factory, user_id, status="completed"
    )

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/schedule",
        json={"estimated_minutes": 90},
    )

    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_patch_schedule_task_not_found_returns_404(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.patch(
        f"/api/v1/tasks/{uuid4()}/schedule",
        json={"estimated_minutes": 90},
    )

    assert response.status_code == 404, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": "completed"},
        {"estimated_minutes": 0},
        {"preferred_end_at": "2026-11-24T10:00:00"},
    ],
)
async def test_patch_schedule_invalid_payload_returns_422(
    api_client_ctx, payload
):
    client, user_id, factory = api_client_ctx
    task_id, _ = await create_task_with_block(factory, user_id)

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/schedule", json=payload
    )

    assert response.status_code == 422, response.text
