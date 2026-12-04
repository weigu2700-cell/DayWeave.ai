from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.infrastructure.database.models import CalendarEvent, Task, TaskTimeBlock


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 23, hour, minute, tzinfo=timezone.utc)


def iso(value: datetime) -> str:
    return value.isoformat()


def query_params(start: datetime, end: datetime) -> dict:
    return {"windows_start": iso(start), "windows_end": iso(end)}


@pytest.mark.asyncio
async def test_get_agenda_success(api_client_ctx):
    client, user_id, factory = api_client_ctx
    task_id = uuid4()

    async with factory() as session:
        async with session.begin():
            session.add(
                Task(
                    id=task_id,
                    user_id=user_id,
                    title="面试准备",
                    estimated_minutes=60,
                    priority=2,
                    allow_split=False,
                    status="in_progress",
                )
            )
            await session.flush()
            session.add(
                TaskTimeBlock(
                    id=uuid4(),
                    task_id=task_id,
                    start_at=dt(10),
                    end_at=dt(11),
                    status="scheduled",
                )
            )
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

    response = await client.get(
        "/api/v1/agenda", params=query_params(dt(8), dt(18))
    )

    assert response.status_code == 200, response.text
    items = response.json()
    assert len(items) == 2

    task_item = next(item for item in items if item["type"] == "task_block")
    calendar_item = next(
        item for item in items if item["type"] == "calendar_event"
    )

    assert task_item["title"] == "面试准备"
    assert task_item["task_id"] == str(task_id)
    assert task_item["task_status"] == "in_progress"
    assert calendar_item["title"] == "周会"
    assert calendar_item["task_id"] is None
    assert calendar_item["task_status"] is None


@pytest.mark.asyncio
async def test_get_agenda_empty(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.get(
        "/api/v1/agenda", params=query_params(dt(8), dt(18))
    )

    assert response.status_code == 200, response.text
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_agenda_invalid_window_returns_422(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.get(
        "/api/v1/agenda", params=query_params(dt(18), dt(9))
    )

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_get_agenda_window_too_large_returns_422(api_client_ctx):
    client, _, _ = api_client_ctx
    start = dt(8)
    end = start + timedelta(days=9)

    response = await client.get(
        "/api/v1/agenda", params=query_params(start, end)
    )

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_get_agenda_missing_params_returns_422(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.get("/api/v1/agenda")

    assert response.status_code == 422, response.text
