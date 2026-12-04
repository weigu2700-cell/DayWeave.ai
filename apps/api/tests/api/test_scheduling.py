
from datetime import datetime
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient


def dt(hour: int, minute: int = 0) -> str:
    return (
        f"2026-11-23T"
        f"{hour:02d}:{minute:02d}:00+00:00"
    )


async def create_test_task(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/tasks",
        json={
            "title": "准备技术面试",
            "estimated_minutes": 90,
            "priority": 2,
            "allow_split": False,
            "earliest_start_at": dt(11, 30),
            "deadline_at": dt(16),
        },
    )

    assert response.status_code == 201, response.text
    return response.json()["id"]


def schedule_payload(
    start: str | None = None,
    end: str | None = None,
) -> dict:
    return {
        "window_start": start or dt(9),
        "window_end": end or dt(18),
    }


# API-01：正常排程
@pytest.mark.asyncio
async def test_schedule_task_success(api_client):
    client, user_id = api_client
    task_id = await create_test_task(client)

    response = await client.post(
        f"/api/v1/tasks/{task_id}/schedule",
        json=schedule_payload(),
    )

    assert response.status_code == 201, response.text

    block = response.json()

    assert block["task_id"] == task_id
    assert block["status"] == "scheduled"
    assert datetime.fromisoformat(block["start_at"]) == (
        datetime.fromisoformat(dt(11, 30))
    )
    assert datetime.fromisoformat(block["end_at"]) == (
        datetime.fromisoformat(dt(13))
    )


# API-02：重复排程
@pytest.mark.asyncio
async def test_schedule_task_duplicate(api_client):
    client, user_id = api_client
    task_id = await create_test_task(client)
    url = f"/api/v1/tasks/{task_id}/schedule"

    first = await client.post(
        url,
        json=schedule_payload(),
    )

    assert first.status_code == 201, first.text

    second = await client.post(
        url,
        json=schedule_payload(),
    )

    assert second.status_code == 409, second.text


# API-03：任务不存在
@pytest.mark.asyncio
async def test_schedule_task_not_found(api_client):
    client, user_id = api_client

    response = await client.post(
        f"/api/v1/tasks/{uuid4()}/schedule",
        json=schedule_payload(),
    )

    assert response.status_code == 404, response.text


# API-04：非法排程窗口
@pytest.mark.asyncio
async def test_schedule_invalid_window(api_client):
    client, user_id = api_client
    task_id = await create_test_task(client)

    response = await client.post(
        f"/api/v1/tasks/{task_id}/schedule",
        json=schedule_payload(
            start=dt(18),
            end=dt(9),
        ),
    )

    assert response.status_code == 422, response.text


# API-05：没有可行时间
@pytest.mark.asyncio
async def test_schedule_no_available_slot(api_client):
    client, user_id = api_client
    task_id = await create_test_task(client)

    response = await client.post(
        f"/api/v1/tasks/{task_id}/schedule",
        json=schedule_payload(
            start=dt(9),
            end=dt(10),
        ),
    )

    assert response.status_code == 409, response.text
