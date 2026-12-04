
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_scheduling_service
from app.core.config import settings
from app.infrastructure.database.models import User, Task, TaskTimeBlock


def dt(hour: int) -> datetime:
    return datetime(
        2026, 11, 23,
        hour,
        tzinfo=timezone.utc,
    )


@pytest.mark.asyncio
async def test_concurrent_scheduling_same_user():

    # 1. 严格限制测试数据库
    url = make_url(settings.database_url)

    if url.database != "dayweave_test":
        raise RuntimeError(
            f"禁止并发测试连接数据库：{url.database}"
        )

    engine = create_async_engine(
        url,
        isolation_level="READ COMMITTED",
    )

    normal_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    user_id = uuid4()
    task_a_id = uuid4()
    task_b_id = uuid4()

    # 两个测试专用同步信号
    a_locked = asyncio.Event()
    release_a = asyncio.Event()
    b_attempting = asyncio.Event()

    running_tasks = []

    try:
        # 2. 创建真实测试数据并提交
        async with normal_factory() as session:
            async with session.begin():

                session.add(
                    User(
                        id=user_id,
                        display_name="并发测试用户",
                        email=f"{user_id.hex}@example.com",
                        password_hash="test-only",
                        timezone="UTC",
                    )
                )
                await session.flush()

                for task_id, title in [
                    (task_a_id, "任务 A"),
                    (task_b_id, "任务 B"),
                ]:
                    session.add(
                        Task(
                            id=task_id,
                            user_id=user_id,
                            title=title,
                            estimated_minutes=60,
                            priority=2,
                            allow_split=False,
                            status="pending",
                        )
                    )

        # 3. 测试专用 Session：
        # A 获得行锁后，暂停执行
        class PausedSession(AsyncSession):
            async def scalar(
                self, statement, params=None, **kwargs
            ):
                result = await super().scalar(
                    statement,
                    params=params,
                    **kwargs,
                )

                # SchedulingService 的第一个 scalar
                # 必须是 SELECT users.id FOR UPDATE
                if not a_locked.is_set():
                    a_locked.set()
                    await release_a.wait()

                return result

        # 4. 测试专用 Session：
        # 记录 B 开始尝试获取锁的时机
        class SignalingSession(AsyncSession):
            async def scalar(
                self, statement, params=None, **kwargs
            ):
                if not b_attempting.is_set():
                    b_attempting.set()

                return await super().scalar(
                    statement,
                    params=params,
                    **kwargs,
                )

        async def schedule(task_id, session_class):
            factory = async_sessionmaker(
                engine,
                class_=session_class,
                expire_on_commit=False,
            )

            async with factory() as session:
                service = build_scheduling_service(session)

                return await service.schedule_task(
                    task_id=task_id,
                    user_id=user_id,
                    window_start=dt(9),
                    window_end=dt(11),
                )

        # 5. 启动请求 A
        task_a = asyncio.create_task(
            schedule(task_a_id, PausedSession)
        )
        running_tasks.append(task_a)

        # 等待 A 真正获得行锁
        await asyncio.wait_for(
            a_locked.wait(),
            timeout=5,
        )

        # 6. 启动请求 B
        task_b = asyncio.create_task(
            schedule(task_b_id, SignalingSession)
        )
        running_tasks.append(task_b)

        await asyncio.wait_for(
            b_attempting.wait(),
            timeout=5,
        )

        # 给 B 时间执行数据库加锁请求
        await asyncio.sleep(0.2)

        if task_b.done():
            # 优先抛出真实数据库异常
            error = task_b.exception()
            if error is not None:
                raise error

            pytest.fail(
                "请求 B 在 A 释放锁之前就完成了"
            )

        # 7. 放行 A
        # A 写入任务时间块并提交，释放用户行锁
        release_a.set()

        result_a, result_b = await asyncio.wait_for(
            asyncio.gather(task_a, task_b),
            timeout=10,
        )

        # 8. 检查返回结果
        assert result_a is not None
        assert result_b is not None

        assert (
            result_a.start_at,
            result_a.end_at,
        ) == (dt(9), dt(10))

        assert (
            result_b.start_at,
            result_b.end_at,
        ) == (dt(10), dt(11))

        # 9. 使用独立 Session 查询数据库
        async with normal_factory() as session:
            rows = (
                await session.scalars(
                    select(TaskTimeBlock).where(
                        TaskTimeBlock.task_id.in_(
                            [task_a_id, task_b_id]
                        )
                    )
                )
            ).all()

            assert len(rows) == 2

            assert {
                row.task_id for row in rows
            } == {task_a_id, task_b_id}

            assert {
                (row.start_at, row.end_at)
                for row in rows
            } == {
                (dt(9), dt(10)),
                (dt(10), dt(11)),
            }

    finally:
        # 发生断言失败时，也必须放行等待中的请求
        release_a.set()

        for task in running_tasks:
            if not task.done():
                task.cancel()

        if running_tasks:
            await asyncio.gather(
                *running_tasks,
                return_exceptions=True,
            )

        # 10. 清理测试数据
        # 注意外键删除顺序
        try:
            async with normal_factory() as session:
                async with session.begin():
                    await session.execute(
                        delete(TaskTimeBlock).where(
                            TaskTimeBlock.task_id.in_(
                                [task_a_id, task_b_id]
                            )
                        )
                    )

                    await session.execute(
                        delete(Task).where(
                            Task.id.in_(
                                [task_a_id, task_b_id]
                            )
                        )
                    )

                    await session.execute(
                        delete(User).where(
                            User.id == user_id
                        )
                    )
        finally:
            await engine.dispose()
