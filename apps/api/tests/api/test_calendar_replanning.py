import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bootstrap.composition import build_planning_service, build_scheduling_service
from app.core.config import settings
from app.core.exceptions import ScheduleConflictError
from app.infrastructure.database.models import CalendarEvent, Task, TaskTimeBlock, User
from app.modules.planning.application.planning_schemas import CalendarEventReplanRequest
from app.modules.planning.domain.engine.models import TimeRange
from app.modules.planning.application.scheduling_protocol import AutoSchedulingRequest
from tests.application.test_create_tasks_and_schedule import create_user

pytestmark = pytest.mark.asyncio
EVENTS = "/api/v1/calendar-events"
REPLAN = f"{EVENTS}/replan"


def future() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1)


def event_at(start, minutes=60):
    return {"start_at": start.isoformat(), "end_at": (start + timedelta(minutes=minutes)).isoformat()}


def payload(start, capacity=120):
    return {
        "event": {"title": "固定会议", **event_at(start)},
        "window": event_at(start, 180),
        "availability": [event_at(start + timedelta(hours=1), capacity)] if capacity else [],
    }


async def seed(factory, user_id, start, *, estimated=60, duration=60, status="scheduled", locked=False):
    async with factory.begin() as session:
        task = Task(user_id=user_id, title="待重排", estimated_minutes=estimated, allow_split=True)
        session.add(task)
        await session.flush()
        block = TaskTimeBlock(
            task_id=task.id, start_at=start, end_at=start + timedelta(minutes=duration),
            status=status, is_locked=locked,
        )
        session.add(block)
        await session.flush()
        return task.id, block.id


async def test_replan_entry_creates_event_without_conflicts(api_client):
    client, _ = api_client
    response = await client.post(REPLAN, json=payload(future()))
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["cancelled_block_ids"] == result["new_block_ids"] == result["workloads"] == []
    assert (await client.get(f'{EVENTS}/{result["event"]["id"]}')).status_code == 200


async def test_auto_block_moves_and_existing_reservation_is_counted_once(api_client_ctx):
    client, user_id, factory = api_client_ctx
    start = future()
    task_id, retained_id = await seed(factory, user_id, start + timedelta(days=1), duration=30)
    original_range = TimeRange(start, start + timedelta(minutes=30))
    async with factory() as session:
        original = await build_scheduling_service(session).auto_schedule_tasks(
            user_id=user_id, task_ids=(task_id,),
            planning_request=AutoSchedulingRequest(window=original_range, availability=(original_range,)),
        )
    original_id, = original.persisted_block_ids

    # 旧接口保留其冲突行为。显式重规划入口才允许挪走自动块。
    assert (await client.post(EVENTS, json=payload(start)["event"])).status_code == 409
    response = await client.post(REPLAN, json=payload(start))
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["cancelled_block_ids"] == [str(original_id)]
    workload, = result["workloads"]
    assert (workload["reserved_minutes"], workload["allocated_minutes"], workload["unallocated_minutes"]) == (30, 30, 0)

    async with factory() as session:
        retained = await session.get(TaskTimeBlock, retained_id)
        original_block = await session.get(TaskTimeBlock, original_id)
        replacement = await session.get(TaskTimeBlock, UUID(result["new_block_ids"][0]))
        assert retained is not None and retained.status == "scheduled" and retained.start_at == start + timedelta(days=1)
        assert original_block is not None and original_block.status == "cancelled"
        assert replacement is not None and not replacement.is_locked
        assert replacement.start_at == start + timedelta(hours=1)
        assert replacement.end_at - replacement.start_at == timedelta(minutes=30)


@pytest.mark.parametrize(("capacity", "expected"), [(30, 30), (0, 60)])
async def test_capacity_shortage_preserves_task_and_returns_gap(api_client_ctx, capacity, expected):
    client, user_id, factory = api_client_ctx
    start = future()
    task_id, _ = await seed(factory, user_id, start)
    response = await client.post(REPLAN, json=payload(start, capacity))
    assert response.status_code == 201, response.text
    summary, = response.json()["workloads"]
    assert summary["unallocated_minutes"] == expected
    assert summary["allocated_minutes"] == capacity
    assert (await client.get(f"/api/v1/tasks/{task_id}")).status_code == 200


@pytest.mark.parametrize("protected", ["fixed", "locked", "started", "completed"])
async def test_protected_occupancy_rejects_entire_event(api_client_ctx, protected):
    client, user_id, factory = api_client_ctx
    start = future() if protected != "started" else datetime.now(timezone.utc) - timedelta(minutes=20)
    if protected == "fixed":
        assert (await client.post(EVENTS, json=payload(start)["event"])).status_code == 201
        block_id = None
    else:
        status = "completed" if protected == "completed" else "scheduled"
        _, block_id = await seed(factory, user_id, start, status=status, locked=protected == "locked")
    response = await client.post(REPLAN, json=payload(start))
    assert response.status_code == 409
    async with factory() as session:
        events = (await session.scalars(select(CalendarEvent).where(CalendarEvent.user_id == user_id))).all()
        assert len(events) == int(protected == "fixed")
        if block_id is not None:
            block = await session.get(TaskTimeBlock, block_id)
            assert block is not None and block.start_at == start and block.status == status


async def test_fault_after_flush_rolls_back_event_and_replacements(session_factory, monkeypatch):
    user_id, start = uuid4(), future()
    await create_user(session_factory, user_id)
    task_id, block_id = await seed(session_factory, user_id, start)
    async with session_factory() as session:
        flush = session.flush

        async def fail_after_flush():
            await flush()
            raise RuntimeError("after flush")

        monkeypatch.setattr(session, "flush", fail_after_flush)
        service = build_planning_service(session)
        with pytest.raises(RuntimeError, match="after flush"):
            await service.create_event_with_replanning(user_id, CalendarEventReplanRequest.model_validate(payload(start)))

    async with session_factory() as session:
        assert not (await session.scalars(select(CalendarEvent).where(CalendarEvent.user_id == user_id))).all()
        blocks = (await session.scalars(select(TaskTimeBlock).where(TaskTimeBlock.task_id == task_id))).all()
        assert [(block.id, block.status, block.start_at) for block in blocks] == [(block_id, "scheduled", start)]


async def test_replan_isolates_other_users(api_client_ctx):
    client, _, factory = api_client_ctx
    stranger, start = uuid4(), future()
    await create_user(factory, stranger)
    _, block_id = await seed(factory, stranger, start)
    response = await client.post(REPLAN, json=payload(start))
    assert response.status_code == 201, response.text
    assert response.json()["cancelled_block_ids"] == []
    async with factory() as session:
        block = await session.get(TaskTimeBlock, block_id)
        assert block is not None and block.status == "scheduled" and block.start_at == start


async def test_concurrent_replans_serialize_with_real_postgresql():
    url = make_url(settings.database_url)
    assert url.database == "dayweave_test" and url.get_backend_name() == "postgresql"
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id, start = uuid4(), future()
    try:
        await create_user(factory, user_id)
        task_id, block_id = await seed(factory, user_id, start)
        barrier = asyncio.Barrier(2)
        data = CalendarEventReplanRequest.model_validate(payload(start))

        async def run():
            async with factory() as session:
                await barrier.wait()
                try:
                    return await build_planning_service(session).create_event_with_replanning(user_id, data)
                except ScheduleConflictError:
                    return None

        async with asyncio.timeout(10):
            outcomes = await asyncio.gather(run(), run())
        success, = [outcome for outcome in outcomes if outcome is not None]
        assert success.cancelled_block_ids == (block_id,)
        async with factory() as session:
            events = (await session.scalars(select(CalendarEvent).where(CalendarEvent.user_id == user_id))).all()
            assert len(events) == 1
            blocks = (await session.scalars(select(TaskTimeBlock).where(
                TaskTimeBlock.task_id == task_id, TaskTimeBlock.status == "scheduled",
            ))).all()
            replacement, = blocks
            assert replacement.start_at >= events[0].end_at
    finally:
        try:
            async with factory.begin() as session:
                tasks = select(Task.id).where(Task.user_id == user_id)
                await session.execute(delete(TaskTimeBlock).where(TaskTimeBlock.task_id.in_(tasks)))
                await session.execute(delete(Task).where(Task.user_id == user_id))
                await session.execute(delete(CalendarEvent).where(CalendarEvent.user_id == user_id))
                await session.execute(delete(User).where(User.id == user_id))
        finally:
            await engine.dispose()
