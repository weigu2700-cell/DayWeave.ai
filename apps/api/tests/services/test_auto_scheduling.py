import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_scheduling_service
from app.core.config import settings
from app.core.exceptions import TaskNotFoundError
from app.infrastructure.database.models import CalendarEvent, Task, TaskTimeBlock, User
from app.modules.planning.domain.engine.models import SchedulingPolicy, TimeRange
from app.modules.planning.application.scheduling_protocol import SchedulingOperations
from app.modules.planning.application.service import scheduling_service
from app.modules.planning.schema.scheduling_models import AutoSchedulingRequest


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 23, hour, minute, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fixed_scheduling_clock(monkeypatch):
    monkeypatch.setattr(scheduling_service, "_utc_now", lambda: dt(8))


def auto_request(
    *,
    start: datetime | None = None,
    end: datetime | None = None,
    availability: tuple[TimeRange, ...] | None = None,
) -> AutoSchedulingRequest:
    start = start or dt(9)
    end = end or dt(18)
    return AutoSchedulingRequest(
        window=TimeRange(start, end),
        availability=availability or (TimeRange(start, end),),
        policy=SchedulingPolicy(min_block_minutes=30),
    )


async def create_user_and_task(
    factory,
    *,
    estimated_minutes: int = 60,
    allow_split: bool = True,
    events: tuple[tuple[datetime, datetime], ...] = (),
    blocks: tuple[tuple[datetime, datetime], ...] = (),
) -> tuple:
    user_id, task_id = uuid4(), uuid4()
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="自动排程用户",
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
                    title="自动排程任务",
                    estimated_minutes=estimated_minutes,
                    allow_split=allow_split,
                    priority=2,
                    status="pending",
                )
            )
            await session.flush()
            for start, end in events:
                session.add(
                    CalendarEvent(
                        id=uuid4(),
                        user_id=user_id,
                        title="固定日程",
                        start_at=start,
                        end_at=end,
                        is_deleted=False,
                    )
                )
            for start, end in blocks:
                session.add(
                    TaskTimeBlock(
                        task_id=task_id,
                        start_at=start,
                        end_at=end,
                        status="scheduled",
                    )
                )
            await session.flush()
    return user_id, task_id


def test_protocol_keeps_manual_and_auto_methods():
    # 手动排程的 HTTP 契约与新自动排程协议必须同时存在。
    assert hasattr(SchedulingOperations, "schedule_task")
    assert hasattr(SchedulingOperations, "auto_schedule_tasks")


@pytest.mark.asyncio
async def test_partial_and_no_slot_are_normal(session_factory):
    """部分排程与无可行时间是正常业务结果，不是异常。"""
    user_id, task_id = await create_user_and_task(
        session_factory,
        estimated_minutes=60,
        events=((dt(9, 30), dt(18)),),
    )
    async with session_factory() as session:
        result = await build_scheduling_service(session).auto_schedule_tasks(
            user_id=user_id,
            task_ids=(task_id,),
            planning_request=auto_request(
                availability=(TimeRange(dt(9), dt(9, 30)),)
            ),
        )

    summary = result.plan.summaries[0]
    assert summary.coverage == "partial"
    assert summary.unallocated_minutes == 30
    assert len(result.persisted_block_ids) == 1

    user_id2, task_id2 = await create_user_and_task(
        session_factory,
        estimated_minutes=60,
        events=((dt(9), dt(18)),),
    )
    async with session_factory() as session:
        result2 = await build_scheduling_service(session).auto_schedule_tasks(
            user_id=user_id2,
            task_ids=(task_id2,),
            planning_request=auto_request(),
        )

    summary2 = result2.plan.summaries[0]
    assert summary2.coverage == "unscheduled"
    assert summary2.reason == "insufficient_capacity"
    assert result2.persisted_block_ids == ()


@pytest.mark.asyncio
async def test_auto_schedule_rejects_foreign_task(session_factory):
    """其他用户的任务不能被读取或排程。"""
    owner_id, task_id = await create_user_and_task(session_factory)
    other_id = uuid4()
    async with session_factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=other_id,
                    display_name="其他用户",
                    email=f"test-{other_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )

    async with session_factory() as session:
        with pytest.raises(TaskNotFoundError):
            await build_scheduling_service(session).auto_schedule_tasks(
                user_id=other_id,
                task_ids=(task_id,),
                planning_request=auto_request(),
            )

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(TaskTimeBlock)
            .where(TaskTimeBlock.task_id == task_id)
        )
        assert count == 0


@pytest.mark.asyncio
async def test_auto_schedule_ignores_other_users_occupancy(session_factory):
    """其他用户的固定日程不影响当前用户的可用时间。"""
    await create_user_and_task(
        session_factory, events=((dt(9), dt(18)),)
    )
    other_user_id, other_task = await create_user_and_task(session_factory)

    async with session_factory() as session:
        result = await build_scheduling_service(session).auto_schedule_tasks(
            user_id=other_user_id,
            task_ids=(other_task,),
            planning_request=auto_request(),
        )

    assert len(result.plan.blocks) == 1
    assert result.plan.blocks[0].start_at == dt(9)
    assert result.plan.blocks[0].end_at == dt(10)


@pytest.mark.asyncio
async def test_existing_block_not_allocated_twice(session_factory):
    """已有排程只计入已完成工作量，不重复分配同一区间。"""
    user_id, task_id = await create_user_and_task(
        session_factory,
        estimated_minutes=90,
        blocks=((dt(9), dt(10)),),
    )
    request = auto_request(
        start=dt(9),
        end=dt(12),
        availability=(TimeRange(dt(9), dt(12)),),
    )

    for expected_blocks in (2, 2):
        async with session_factory() as session:
            result = await build_scheduling_service(session).auto_schedule_tasks(
                user_id=user_id,
                task_ids=(task_id,),
                planning_request=request,
            )
        assert result.plan.summaries[0].coverage in ("complete", "partial")

        async with session_factory() as session:
            rows = (
                await session.scalars(
                    select(TaskTimeBlock).where(
                        TaskTimeBlock.task_id == task_id,
                        TaskTimeBlock.status == "scheduled",
                    )
                )
            ).all()
        assert len(rows) == expected_blocks
        intervals = sorted((row.start_at, row.end_at) for row in rows)
        assert all(
            left[1] <= right[0]
            for left, right in zip(intervals, intervals[1:])
        )
        assert intervals == [(dt(9), dt(10)), (dt(10), dt(10, 30))]


@pytest.mark.asyncio
async def test_concurrent_auto_schedule_same_user():
    """同一用户并发排程由数据库行锁串行化，不产生重叠时间块。"""
    url = make_url(settings.database_url)
    if url.get_backend_name() != "postgresql" or url.database != "dayweave_test":
        raise RuntimeError("并发测试必须使用 PostgreSQL dayweave_test 数据库")

    engine = create_async_engine(url, isolation_level="READ COMMITTED")
    normal_factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id, task_a_id, task_b_id = uuid4(), uuid4(), uuid4()

    a_locked = asyncio.Event()
    release_a = asyncio.Event()
    b_attempting = asyncio.Event()
    running: list[asyncio.Task] = []

    try:
        async with normal_factory() as session:
            async with session.begin():
                session.add(
                    User(
                        id=user_id,
                        display_name="并发排程用户",
                        email=f"test-{user_id.hex}@example.com",
                        password_hash="test-only",
                        timezone="UTC",
                    )
                )
                await session.flush()
                for task_id in (task_a_id, task_b_id):
                    session.add(
                        Task(
                            id=task_id,
                            user_id=user_id,
                            title="并发任务",
                            estimated_minutes=60,
                            allow_split=True,
                            priority=2,
                            status="pending",
                        )
                    )

        # 第一次 scalar 是用户行锁查询：A 取得锁后暂停，不放行事务。
        class PausedSession(AsyncSession):
            async def scalar(self, statement, params=None, **kwargs):
                result = await super().scalar(statement, params, **kwargs)
                if not a_locked.is_set():
                    a_locked.set()
                    await release_a.wait()
                return result

        class SignalingSession(AsyncSession):
            async def scalar(self, statement, params=None, **kwargs):
                if not b_attempting.is_set():
                    b_attempting.set()
                return await super().scalar(statement, params, **kwargs)

        async def run(task_id, session_class):
            factory = async_sessionmaker(
                engine, class_=session_class, expire_on_commit=False
            )
            async with factory() as session:
                return await build_scheduling_service(
                    session
                ).auto_schedule_tasks(
                    user_id=user_id,
                    task_ids=(task_id,),
                    planning_request=auto_request(),
                )

        task_a = asyncio.create_task(run(task_a_id, PausedSession))
        running.append(task_a)
        await asyncio.wait_for(a_locked.wait(), timeout=5)

        task_b = asyncio.create_task(run(task_b_id, SignalingSession))
        running.append(task_b)
        await asyncio.wait_for(b_attempting.wait(), timeout=5)
        await asyncio.sleep(0.2)

        if task_b.done():
            error = task_b.exception()
            if error is not None:
                raise error
            pytest.fail("请求 B 在 A 释放行锁之前就完成了")

        release_a.set()
        result_a, result_b = await asyncio.wait_for(
            asyncio.gather(task_a, task_b), timeout=10
        )

        assert result_a.persisted_block_ids
        assert result_b.persisted_block_ids

        async with normal_factory() as session:
            rows = (
                await session.scalars(
                    select(TaskTimeBlock).where(
                        TaskTimeBlock.task_id.in_((task_a_id, task_b_id))
                    )
                )
            ).all()
        assert len(rows) == 2
        intervals = sorted((row.start_at, row.end_at) for row in rows)
        assert intervals == [(dt(9), dt(10)), (dt(10), dt(11))]
    finally:
        release_a.set()
        for task in running:
            if not task.done():
                task.cancel()
        if running:
            await asyncio.gather(*running, return_exceptions=True)
        try:
            async with normal_factory() as session:
                async with session.begin():
                    await session.execute(
                        delete(TaskTimeBlock).where(
                            TaskTimeBlock.task_id.in_((task_a_id, task_b_id))
                        )
                    )
                    await session.execute(
                        delete(Task).where(
                            Task.id.in_((task_a_id, task_b_id))
                        )
                    )
                    await session.execute(
                        delete(User).where(User.id == user_id)
                    )
        finally:
            await engine.dispose()
