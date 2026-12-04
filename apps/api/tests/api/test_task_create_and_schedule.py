from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.exceptions import ScheduleConflictError
from app.infrastructure.database.models import Task, TaskTimeBlock
from app.main import app
from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
from app.modules.planning.application.service.scheduling_service import SchedulingService
from app.modules.tasks.application.service.task_service import TaskService
from tests._auth_helpers import create_user_with_token

pytestmark = pytest.mark.asyncio
TASKS = "/api/v1/tasks"
CREATE = f"{TASKS}/create-and-schedule"


def payload(capacity=None):
    body = {"task": {"title": "写计划", "estimated_minutes": 60, "allow_split": True}}
    if capacity is not None:
        start = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1)
        window = {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=2)).isoformat()}
        body["planning"] = {
            "window": window,
            "availability": (
                [{"start_at": start.isoformat(), "end_at": (start + timedelta(minutes=capacity)).isoformat()}]
                if capacity else []
            ),
        }
    return body


async def scheduled_blocks(factory, task_id):
    async with factory() as session:
        return list((await session.scalars(select(TaskTimeBlock).where(
            TaskTimeBlock.task_id == UUID(task_id),
        ))).all())


@pytest.mark.parametrize(
    ("capacity", "state", "coverage", "allocated", "remaining"),
    [
        (60, "succeeded", "complete", 60, 0),
        (30, "succeeded", "partial", 30, 30),
        (0, "succeeded", "unscheduled", 0, 60),
        (None, "not_attempted", None, None, None),
    ],
)
async def test_creation_and_scheduling_report_separate_outcomes(
    api_client_ctx, capacity, state, coverage, allocated, remaining,
):
    client, _, factory = api_client_ctx
    body = payload(capacity)
    if capacity == 0:
        window = body["planning"]["window"]
        body["planning"]["availability"] = [window]
        event = await client.post("/api/v1/calendar-events", json={"title": "占用", **window})
        assert event.status_code == 201, event.text
    response = await client.post(CREATE, json=body, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    result = response.json()
    assert (await client.get(f'{TASKS}/{result["task_id"]}')).status_code == 200
    scheduling = result["scheduling"]
    assert (scheduling["state"], scheduling["coverage"], scheduling["allocated_minutes"], scheduling["unallocated_minutes"]) == (
        state, coverage, allocated, remaining,
    )
    blocks = await scheduled_blocks(factory, result["task_id"])
    assert sorted(str(block.id) for block in blocks) == sorted(scheduling["block_ids"])
    assert sum((b.end_at - b.start_at) // timedelta(minutes=1) for b in blocks) == (allocated or 0)
    if capacity is None:
        assert scheduling["reason"] == "no_planning_window"


@pytest.mark.parametrize("known", [True, False])
async def test_schedule_failure_keeps_committed_task(api_client_ctx, monkeypatch, known):
    client, _, factory = api_client_ctx
    if known:
        async def fail_schedule(*args, **kwargs):
            raise ScheduleConflictError("排程数据冲突")
        monkeypatch.setattr(SchedulingService, "auto_schedule_tasks", fail_schedule)
    else:
        original_add = TaskTimeBlockRepository.add

        def fail_add(self, block):
            original_add(self, block)
            raise RuntimeError("内部故障")
        monkeypatch.setattr(TaskTimeBlockRepository, "add", fail_add)
    response = await client.post(CREATE, json=payload(60), headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["scheduling"]["state"] == ("failed" if known else "unknown")
    assert (await client.get(f'{TASKS}/{result["task_id"]}')).status_code == 200
    assert await scheduled_blocks(factory, result["task_id"]) == []


async def test_same_key_after_response_loss_reuses_task_and_existing_blocks(api_client_ctx, monkeypatch):
    client, owner, factory = api_client_ctx
    body = payload(60)
    headers = {"Idempotency-Key": str(uuid4())}
    original_create = TaskService.create_task_idempotently

    async def lose_response(self, **kwargs):
        await original_create(self, **kwargs)
        raise ConnectionError("内部故障")

    with monkeypatch.context() as patch:
        patch.setattr(TaskService, "create_task_idempotently", lose_response)
        lost = await client.post(CREATE, json=body, headers=headers)

    assert lost.status_code == 503
    assert "原幂等键" in lost.json()["detail"]
    assert "内部故障" not in lost.json()["detail"]

    first = await client.post(CREATE, json=body, headers=headers)
    replay = await client.post(CREATE, json=body, headers=headers)
    assert first.status_code == replay.status_code == 201
    task_id = first.json()["task_id"]
    assert task_id == replay.json()["task_id"]
    assert replay.json()["scheduling"]["block_ids"] == []
    assert replay.json()["scheduling"]["unallocated_minutes"] == 0
    assert len(await scheduled_blocks(factory, task_id)) == 1
    async with factory() as session:
        assert list(await session.scalars(select(Task.id).where(Task.user_id == owner))) == [UUID(task_id)]

    changed = await client.post(CREATE, json={"task": body["task"]}, headers=headers)
    assert changed.status_code == 409
    changed_task = await client.post(
        CREATE, json={**body, "task": {**body["task"], "title": "不同任务"}}, headers=headers,
    )
    assert changed_task.status_code == 409


async def test_key_is_required_and_isolated_per_user(api_client_ctx):
    client, _, factory = api_client_ctx
    body = payload()
    assert (await client.post(CREATE, json=body)).status_code == 422
    assert (await client.post(CREATE, json=body, headers={"Idempotency-Key": "invalid"})).status_code == 422
    key = str(uuid4())
    first = await client.post(CREATE, json=body, headers={"Idempotency-Key": key})
    assert first.status_code == 201, first.text
    _, token = await create_user_with_token(factory, f"other-{uuid4().hex}@example.com")
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver",
        headers={"Authorization": f"Bearer {token}"},
    ) as other:
        second = await other.post(CREATE, json=body, headers={"Idempotency-Key": key})
        assert second.status_code == 201, second.text
        assert second.json()["task_id"] != first.json()["task_id"]
        assert (await other.get(f'{TASKS}/{first.json()["task_id"]}')).status_code == 404


async def test_response_loss_after_schedule_commit_does_not_repeat_blocks(api_client_ctx, monkeypatch):
    client, _, factory = api_client_ctx
    body = payload(60)
    headers = {"Idempotency-Key": str(uuid4())}
    original_schedule = SchedulingService.auto_schedule_tasks

    async def lose_schedule_response(self, **kwargs):
        await original_schedule(self, **kwargs)
        raise ConnectionError("排程响应丢失")

    with monkeypatch.context() as patch:
        patch.setattr(SchedulingService, "auto_schedule_tasks", lose_schedule_response)
        first = await client.post(CREATE, json=body, headers=headers)

    assert first.status_code == 201, first.text
    task_id = first.json()["task_id"]
    assert first.json()["scheduling"]["state"] == "unknown"
    original, = await scheduled_blocks(factory, task_id)
    retry = await client.post(CREATE, json=body, headers=headers)
    assert retry.status_code == 201, retry.text
    assert retry.json()["task_id"] == task_id
    assert retry.json()["scheduling"]["block_ids"] == []
    assert [block.id for block in await scheduled_blocks(factory, task_id)] == [original.id]
