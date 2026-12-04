from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests._auth_helpers import create_user_with_token

TASKS = "/api/v1/tasks"
EVENTS = "/api/v1/calendar-events"
BLOCKS = "/api/v1/task-blocks"
AGENDA = "/api/v1/agenda"

pytestmark = pytest.mark.asyncio


def soon():
    return (datetime.now(timezone.utc) + timedelta(days=1)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )


def time_range(start, hours=1):
    return {
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=hours)).isoformat(),
    }


@pytest_asyncio.fixture
async def two_clients(api_client_ctx):
    """返回 (owner_client, stranger_client, owner_id, stranger_id)。"""
    owner_client, owner_id, factory = api_client_ctx
    stranger_id, token = await create_user_with_token(
        factory, f"stranger-{uuid4().hex}@example.com"
    )
    stranger_client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        yield owner_client, stranger_client, owner_id, stranger_id
    finally:
        await stranger_client.aclose()


async def create_task(client, *, title="私有任务"):
    response = await client.post(
        TASKS,
        json={"title": title, "estimated_minutes": 60},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def schedule_task(client, task_id, start):
    response = await client.post(
        f"{TASKS}/{task_id}/schedule",
        json={
            "window_start": start.isoformat(),
            "window_end": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_task_read_isolation(two_clients):
    owner, stranger, _, _ = two_clients
    task_id = await create_task(owner)

    assert (await stranger.get(TASKS)).json() == []
    assert (await stranger.get(f"{TASKS}/{task_id}")).status_code == 404


async def test_task_mutation_isolation(two_clients):
    owner, stranger, _, _ = two_clients
    task_id = await create_task(owner)

    assert (
        await stranger.patch(
            f"{TASKS}/{task_id}/status",
            params={"task_status": "in_progress"},
        )
    ).status_code == 404
    assert (
        await stranger.patch(
            f"{TASKS}/{task_id}",
            json={"title": "被篡改"},
        )
    ).status_code == 404
    assert (
        await stranger.patch(
            f"{TASKS}/{task_id}/constraints",
            json={"estimated_minutes": 30},
        )
    ).status_code == 404

    untouched = await owner.get(f"{TASKS}/{task_id}")
    assert untouched.status_code == 200
    assert untouched.json()["title"] == "私有任务"
    assert untouched.json()["status"] == "pending"


async def test_scheduling_isolation(two_clients):
    owner, stranger, _, _ = two_clients
    start = soon()
    task_id = await create_task(owner)

    assert (
        await stranger.post(
            f"{TASKS}/{task_id}/schedule",
            json={
                "window_start": start.isoformat(),
                "window_end": (start + timedelta(hours=1)).isoformat(),
            },
        )
    ).status_code == 404

    block_id = await schedule_task(owner, task_id, start)
    block_path = f"{BLOCKS}/{block_id}"
    assert (await stranger.get(block_path)).status_code == 404
    assert (
        await stranger.patch(block_path, json=time_range(start))
    ).status_code == 404
    assert (await stranger.delete(block_path)).status_code == 404


async def test_calendar_event_isolation(two_clients):
    owner, stranger, _, _ = two_clients
    start = soon()
    created = await owner.post(
        EVENTS, json={"title": "私人会议", **time_range(start)}
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    path = f"{EVENTS}/{event_id}"

    assert (await stranger.get(path)).status_code == 404
    assert (
        await stranger.patch(path, json={"title": "篡改"})
    ).status_code == 404
    assert (await stranger.delete(path)).status_code == 404

    untouched = await owner.get(path)
    assert untouched.status_code == 200
    assert untouched.json()["title"] == "私人会议"


async def test_agenda_isolation(two_clients):
    owner, stranger, _, _ = two_clients
    start = soon()
    task_id = await create_task(owner)
    block_id = await schedule_task(owner, task_id, start)
    created = await owner.post(
        EVENTS, json={"title": "私人会议", **time_range(start + timedelta(hours=2))}
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]

    params = {
        "windows_start": start.isoformat(),
        "windows_end": (start + timedelta(days=1)).isoformat(),
    }
    stranger_agenda = await stranger.get(AGENDA, params=params)
    assert stranger_agenda.status_code == 200, stranger_agenda.text
    ids = {item["id"] for item in stranger_agenda.json()}
    assert block_id not in ids
    assert event_id not in ids

    # 占用区间按用户隔离：另一用户可在同一时段创建自己的事件
    own_event = await stranger.post(
        EVENTS, json={"title": "另一用户的会议", **time_range(start)}
    )
    assert own_event.status_code == 201, own_event.text
