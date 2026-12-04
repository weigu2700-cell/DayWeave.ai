from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.infrastructure.database.models import Task, TaskTimeBlock
from app.main import app
from tests._auth_helpers import create_user_with_token

pytestmark = pytest.mark.asyncio
TASKS = "/api/v1/tasks"
EVENTS = "/api/v1/calendar-events"
BLOCKS = "/api/v1/task-blocks"


def tomorrow():
    return (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)


def time_range(start, hours=1):
    return {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=hours)).isoformat()}


async def agenda(client, day):
    response = await client.get("/api/v1/agenda", params={
        "windows_start": day.isoformat(), "windows_end": (day + timedelta(days=1)).isoformat(),
    })
    assert response.status_code == 200, response.text
    return response.json()


async def schedule(client, start, *, earliest=None, deadline=None):
    created = await client.post(TASKS, json={"title": "验收任务", "estimated_minutes": 60,
        "earliest_start_at": earliest.isoformat() if earliest else None,
        "deadline_at": deadline.isoformat() if deadline else None})
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    response = await client.post(f"{TASKS}/{task_id}/schedule", json={
        "window_start": start.isoformat(), "window_end": (start + timedelta(hours=1)).isoformat(),
    })
    assert response.status_code == 201, response.text
    return task_id, response.json()["id"]


async def test_event_lifecycle_and_conflicts(api_client):
    client, _ = api_client
    start = tomorrow()
    response = await client.post(EVENTS, json={"title": "会议", "description": "讨论", **time_range(start)})
    assert response.status_code == 201, response.text
    event_id = response.json()["id"]
    path = f"{EVENTS}/{event_id}"
    assert (await client.get(path)).json()["description"] == "讨论"
    assert [row["id"] for row in await agenda(client, start)] == [event_id]

    # Touching endpoints are allowed. Overlap must fail without persisting other edits.
    adjacent = await client.post(EVENTS, json={"title": "相邻", **time_range(start + timedelta(hours=1))})
    assert adjacent.status_code == 201, adjacent.text
    failed = await client.patch(path, json={"title": "不应保存", "end_at": (start + timedelta(hours=2)).isoformat()})
    assert failed.status_code == 409, failed.text
    assert (await client.get(path)).json()["title"] == "会议"

    edited = await client.patch(path, json={"title": "更新会议", "description": None})
    assert edited.status_code == 200 and edited.json()["description"] is None
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(path)).status_code == 404
    assert event_id not in {row["id"] for row in await agenda(client, start)}


async def test_first_schedule_move_cancel_and_reschedule(api_client):
    client, _ = api_client
    start = tomorrow()
    task_id, block_id = await schedule(client, start, earliest=start, deadline=start + timedelta(hours=7))
    path = f"{BLOCKS}/{block_id}"
    assert (await client.get(TASKS)).json()[0]["scheduled_block_id"] == block_id
    assert (await client.get(path)).json()["task_id"] == task_id
    assert (await agenda(client, start))[0]["id"] == block_id

    event_start = start + timedelta(hours=2)
    event = await client.post(EVENTS, json={"title": "占用", **time_range(event_start)})
    assert event.status_code == 201
    blocked = await client.patch(path, json=time_range(event_start))
    assert blocked.status_code == 409
    assert (await client.post(EVENTS, json={"title": "与任务冲突", **time_range(start)})).status_code == 409
    for invalid in (time_range(start - timedelta(hours=1)), time_range(start, 2), time_range(start + timedelta(hours=7))):
        assert (await client.patch(path, json=invalid)).status_code == 409
    assert (await client.get(path)).json()["start_at"] == start.isoformat().replace("+00:00", "Z")

    moved = await client.patch(path, json=time_range(start + timedelta(minutes=30)))
    assert moved.status_code == 200, moved.text
    cancelled = await client.delete(path)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert (await client.delete(path)).status_code == 200
    assert (await client.get(TASKS)).json()[0]["scheduled_block_id"] is None
    assert block_id not in {row["id"] for row in await agenda(client, start)}
    replacement = await client.post(f"{TASKS}/{task_id}/schedule", json={
        "window_start": start.isoformat(), "window_end": (start + timedelta(hours=1)).isoformat(),
    })
    assert replacement.status_code == 201 and replacement.json()["id"] != block_id


async def test_history_is_read_only(api_client_ctx):
    client, _, factory = api_client_ctx
    start = tomorrow()
    _, block_id = await schedule(client, start)
    async with factory.begin() as session:
        block = await session.scalar(select(TaskTimeBlock).where(TaskTimeBlock.id == block_id))
        block.start_at -= timedelta(days=2)
        block.end_at -= timedelta(days=2)

    path = f"{BLOCKS}/{block_id}"
    assert (await client.patch(path, json=time_range(start))).status_code == 409
    assert (await client.delete(path)).status_code == 409
    assert (await client.get(path)).json()["status"] == "scheduled"


async def test_event_and_block_user_isolation(api_client_ctx):
    client, _, factory = api_client_ctx
    start = tomorrow()
    task_id, block_id = await schedule(client, start)
    created = await client.post(EVENTS, json={"title": "私人会议", **time_range(start + timedelta(hours=2))})
    assert created.status_code == 201
    event_id = created.json()["id"]

    _, stranger_token = await create_user_with_token(
        factory, f"stranger-{uuid4().hex}@example.com"
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {stranger_token}"},
    ) as stranger_client:
        assert await agenda(stranger_client, start) == []
        assert (await stranger_client.get(TASKS)).json() == []
        assert (await stranger_client.get(f"{TASKS}/{task_id}")).status_code == 404
        for path in (f"{EVENTS}/{event_id}", f"{BLOCKS}/{block_id}"):
            assert (await stranger_client.get(path)).status_code == 404
            assert (await stranger_client.patch(path, json=time_range(start))).status_code == 404
            assert (await stranger_client.delete(path)).status_code == 404
        # 占用区间也是隔离的：另一用户可以在同一时段创建事件
        assert (await stranger_client.post(EVENTS, json={"title": "另一个用户", **time_range(start)})).status_code == 201


async def test_invalid_time_payloads(api_client):
    client, _ = api_client
    start = tomorrow()
    response = await client.post(EVENTS, json={"title": "无效时段", **time_range(start, 0)})
    assert response.status_code == 422
    response = await client.post(EVENTS, json={"title": "缺少时区", "start_at": "2026-11-25T09:00", **{"end_at": start.isoformat()}})
    assert response.status_code == 422


async def test_cancelled_task_with_leftover_block_does_not_occupy_time(api_client_ctx):
    client, _, factory = api_client_ctx
    start = tomorrow()
    task_id, _ = await schedule(client, start)
    async with factory.begin() as session:
        task = await session.get(Task, UUID(task_id))
        assert task is not None
        task.status = "cancelled"

    created = await client.post(EVENTS, json={"title": "复用空闲时段", **time_range(start)})
    assert created.status_code == 201, created.text
    assert (await client.delete(f"{EVENTS}/{created.json()['id']}")).status_code == 204
    await schedule(client, start)
