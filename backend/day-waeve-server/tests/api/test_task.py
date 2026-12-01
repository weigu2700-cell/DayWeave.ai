from datetime import datetime
from uuid import uuid4

import pytest
from httpx import AsyncClient


def dt(hour: int) -> str:
    return f"2026-11-23T{hour:02d}:00:00+00:00"


def task_payload(**overrides) -> dict:
    payload = {
        "title": "准备技术面试",
        "estimated_minutes": 90,
        "priority": 2,
        "allow_split": False,
    }
    payload.update(overrides)
    return payload


async def create_task(client: AsyncClient, **overrides) -> str:
    response = await client.post(
        "/api/v1/tasks", json=task_payload(**overrides)
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


# ---- POST /tasks ----

@pytest.mark.asyncio
async def test_create_task_success(api_client):
    client, user_id = api_client
    task_id = await create_task(
        client,
        earliest_start_at=dt(9),
        deadline_at=dt(16),
    )

    response = await client.get(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == task_id
    assert body["user_id"] == str(user_id)
    assert body["title"] == "准备技术面试"
    assert body["estimated_minutes"] == 90
    assert body["status"] == "pending"


@pytest.mark.asyncio
async def test_create_task_invalid_time_window_returns_400(api_client):
    client, _ = api_client

    response = await client.post(
        "/api/v1/tasks",
        json=task_payload(
            earliest_start_at=dt(11),
            deadline_at=dt(10),
        ),
    )

    assert response.status_code == 400, response.text
    assert "detail" in response.json()


@pytest.mark.asyncio
async def test_create_task_extra_field_returns_422(api_client):
    client, _ = api_client

    response = await client.post(
        "/api/v1/tasks",
        json=task_payload(status="completed"),
    )

    assert response.status_code == 422, response.text


# ---- GET /tasks/{id} ----

@pytest.mark.asyncio
async def test_get_task_success(api_client):
    client, _ = api_client
    task_id = await create_task(client)

    response = await client.get(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 200, response.text
    assert response.json()["id"] == task_id


@pytest.mark.asyncio
async def test_get_task_not_found_returns_404(api_client):
    client, _ = api_client

    response = await client.get(f"/api/v1/tasks/{uuid4()}")

    assert response.status_code == 404, response.text


# ---- GET /tasks ----

@pytest.mark.asyncio
async def test_list_tasks(api_client):
    client, _ = api_client
    await create_task(client, title="任务 A")
    await create_task(client, title="任务 B")

    response = await client.get("/api/v1/tasks")

    assert response.status_code == 200, response.text
    titles = {task["title"] for task in response.json()}
    assert titles == {"任务 A", "任务 B"}


# ---- PATCH /tasks/{id}/status ----

@pytest.mark.asyncio
async def test_patch_status_to_completed(api_client):
    client, _ = api_client
    task_id = await create_task(client)

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/status",
        params={"task_status": "completed"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_patch_status_idempotent(api_client):
    client, _ = api_client
    task_id = await create_task(client)
    url = f"/api/v1/tasks/{task_id}/status"

    first = await client.patch(url, params={"task_status": "completed"})
    second = await client.patch(url, params={"task_status": "completed"})

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert second.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_patch_status_conflict_returns_409(api_client):
    client, _ = api_client
    task_id = await create_task(client)
    await client.patch(
        f"/api/v1/tasks/{task_id}/status",
        params={"task_status": "cancelled"},
    )

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/status",
        params={"task_status": "completed"},
    )

    assert response.status_code == 409, response.text


@pytest.mark.asyncio
async def test_patch_status_not_found_returns_404(api_client):
    client, _ = api_client

    response = await client.patch(
        f"/api/v1/tasks/{uuid4()}/status",
        params={"task_status": "completed"},
    )

    assert response.status_code == 404, response.text


@pytest.mark.asyncio
async def test_patch_status_missing_param_returns_422(api_client):
    client, _ = api_client
    task_id = await create_task(client)

    response = await client.patch(
        f"/api/v1/tasks/{task_id}/status"
    )

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_create_task_idempotency_key_replays_and_maps_conflict(api_client):
    client, _ = api_client
    headers = {"Idempotency-Key": str(uuid4())}
    payload = task_payload()

    first = await client.post("/api/v1/tasks", json=payload, headers=headers)
    replay = await client.post("/api/v1/tasks", json=payload, headers=headers)
    conflict = await client.post("/api/v1/tasks", json=task_payload(estimated_minutes=30), headers=headers)

    assert first.status_code == replay.status_code == 201
    assert replay.json() == first.json()
    assert conflict.status_code == 409
    assert "Idempotency-Key" in conflict.json()["detail"]


@pytest.mark.asyncio
async def test_create_task_rejects_invalid_idempotency_key(api_client):
    client, _ = api_client
    response = await client.post("/api/v1/tasks", json=task_payload(), headers={"Idempotency-Key": "invalid"})

    assert response.status_code == 422
    assert any(error["loc"] == ["header", "Idempotency-Key"] for error in response.json()["detail"])
