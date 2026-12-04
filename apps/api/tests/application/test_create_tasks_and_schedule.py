from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.modules.planning.application.create_tasks_and_schedule import (
    CreateTasksAndSchedule,
)
from app.modules.planning.application.create_tasks_models import (
    CreateTaskCommand,
    CreateTasksAndScheduleRequest,
)
from app.bootstrap.composition import build_scheduling_service, build_task_service
from app.infrastructure.database.models import Task, TaskTimeBlock, User
from app.modules.planning.domain.engine.models import SchedulingPolicy, TimeRange
from app.modules.tasks.application.task_schemas import TaskCreate
from app.modules.planning.application import scheduling_service
from app.modules.planning.application.scheduling_protocol import AutoSchedulingRequest


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 23, hour, minute, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def fixed_scheduling_clock(monkeypatch):
    monkeypatch.setattr(scheduling_service, "_utc_now", lambda: dt(8))


def command(
    title: str,
    minutes: int = 30,
    *,
    key: UUID | None = None,
    **kwargs,
) -> CreateTaskCommand:
    return CreateTaskCommand(
        data=TaskCreate(
            title=title,
            estimated_minutes=minutes,
            allow_split=True,
            **kwargs,
        ),
        idempotency_key=key or uuid4(),
    )


def auto_request() -> AutoSchedulingRequest:
    return AutoSchedulingRequest(
        window=TimeRange(dt(9), dt(18)),
        availability=(TimeRange(dt(9), dt(18)),),
        policy=SchedulingPolicy(min_block_minutes=30),
    )


async def create_user(factory, user_id: UUID) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="编排测试用户",
                    email=f"test-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


async def counts(factory, user_id: UUID) -> tuple[int, int]:
    async with factory() as session:
        tasks = await session.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.user_id == user_id)
        )
        blocks = await session.scalar(
            select(func.count())
            .select_from(TaskTimeBlock)
            .join(Task, Task.id == TaskTimeBlock.task_id)
            .where(Task.user_id == user_id)
        )
    return tasks or 0, blocks or 0


@pytest.mark.asyncio
async def test_single_task_created_then_scheduled(session_factory):
    """单个任务创建成功后完成自动排程业务闭环。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        use_case = CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=build_scheduling_service(session),
        )
        result = await use_case(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(command("写周报", 30),),
                planning_request=auto_request(),
            )
        )

    assert result.status == "completed"
    assert result.scheduling_state == "succeeded"
    assert len(result.creations) == 1
    assert result.creations[0].state == "created"
    assert result.creations[0].task_id is not None
    assert result.scheduling is not None
    assert result.scheduling.plan.summaries[0].coverage == "complete"
    assert len(result.scheduling.persisted_block_ids) == 1
    assert await counts(session_factory, user_id) == (1, 1)


@pytest.mark.asyncio
async def test_all_then_one_scheduling_pass(
    session_factory, monkeypatch
):
    """多个任务全部创建完成后统一排程一次。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        scheduling = build_scheduling_service(session)
        calls: list[dict] = []
        real_schedule = scheduling.auto_schedule_tasks

        async def spy(**kwargs):
            calls.append(kwargs)
            return await real_schedule(**kwargs)

        monkeypatch.setattr(scheduling, "auto_schedule_tasks", spy)
        use_case = CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=scheduling,
        )
        result = await use_case(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(
                    command("任务一", 30),
                    command("任务二", 30),
                    command("任务三", 30),
                ),
                planning_request=auto_request(),
            )
        )

    assert result.status == "completed"
    assert [item.state for item in result.creations] == ["created"] * 3
    assert len(calls) == 1
    assert calls[0]["task_ids"] == tuple(
        item.task_id for item in result.creations
    )
    assert len(result.scheduling.plan.blocks) == 3
    assert await counts(session_factory, user_id) == (3, 3)


@pytest.mark.asyncio
async def test_second_creation_failure_keeps_first(session_factory):
    """第二个任务创建失败时保留第一个任务，并停止剩余操作。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        use_case = CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=build_scheduling_service(session),
        )
        result = await use_case(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(
                    command("有效任务", 30),
                    command(
                        "时间非法",
                        30,
                        earliest_start_at=dt(12),
                        deadline_at=dt(11),
                    ),
                    command("不应执行", 30),
                ),
                planning_request=auto_request(),
            )
        )

    assert result.status == "stopped_on_failure"
    assert [item.state for item in result.creations] == [
        "created",
        "failed",
        "not_attempted",
    ]
    assert result.scheduling_state == "not_attempted"
    assert await counts(session_factory, user_id) == (1, 0)


@pytest.mark.asyncio
async def test_scheduling_rollback_preserves_tasks(
    session_factory, monkeypatch
):
    """排程事务回滚时已创建任务仍然保留。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        scheduling = build_scheduling_service(session)

        def fail_add(block):
            raise RuntimeError("写入时间块失败")

        monkeypatch.setattr(
            scheduling.task_time_block_repository, "add", fail_add
        )
        use_case = CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=scheduling,
        )
        result = await use_case(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(command("写周报", 30),),
                planning_request=auto_request(),
            )
        )

    assert result.status == "unknown"
    assert result.creations[0].state == "created"
    assert result.scheduling_state == "unknown"
    assert await counts(session_factory, user_id) == (1, 0)


@pytest.mark.asyncio
async def test_unknown_outcome_retry_replays(
    session_factory, monkeypatch
):
    """结果未知不能标为确定失败；重试复用原幂等键，不重复创建。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)
    key = uuid4()
    request = CreateTasksAndScheduleRequest(
        user_id=user_id,
        commands=(command("写周报", 30, key=key),),
        planning_request=auto_request(),
    )

    async with session_factory() as session:
        tasks = build_task_service(session)
        real_create = tasks.create_task_idempotently

        async def lost_response(**kwargs):
            result = await real_create(**kwargs)
            raise ConnectionError("响应丢失")

        monkeypatch.setattr(
            tasks, "create_task_idempotently", lost_response
        )
        use_case = CreateTasksAndSchedule(
            tasks=tasks,
            scheduling=build_scheduling_service(session),
        )
        result = await use_case(request)

    assert result.status == "unknown"
    assert result.creations[0].state == "unknown"
    assert result.creations[0].task_id is None
    assert result.creations[0].command.idempotency_key == key
    assert result.scheduling_state == "not_attempted"
    assert await counts(session_factory, user_id) == (1, 0)

    monkeypatch.setattr(scheduling_service, "_utc_now", lambda: dt(10))
    async with session_factory() as session:
        retry = CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=build_scheduling_service(session),
        )
        replayed = await retry(request)

    assert replayed.scheduling is not None
    assert replayed.scheduling.plan.blocks[0].start_at == dt(10)
    assert replayed.status == "completed"
    assert replayed.creations[0].state == "created"
    assert replayed.creations[0].command.idempotency_key == key
    assert await counts(session_factory, user_id) == (1, 1)


@pytest.mark.asyncio
async def test_key_conflict_is_definite_failure(session_factory):
    """同一幂等键不同参数是确定失败，不是未知结果。"""
    user_id = uuid4()
    await create_user(session_factory, user_id)
    key = uuid4()

    async with session_factory() as session:
        await CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=build_scheduling_service(session),
        )(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(command("原任务", 30, key=key),),
                planning_request=auto_request(),
            )
        )

    async with session_factory() as session:
        result = await CreateTasksAndSchedule(
            tasks=build_task_service(session),
            scheduling=build_scheduling_service(session),
        )(
            CreateTasksAndScheduleRequest(
                user_id=user_id,
                commands=(command("不同任务", 45, key=key),),
                planning_request=auto_request(),
            )
        )

    assert result.status == "stopped_on_failure"
    assert result.creations[0].state == "failed"
    assert result.scheduling_state == "not_attempted"
    assert await counts(session_factory, user_id) == (1, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_snapshot", [{}, {"id": "invalid"}])
async def test_invalid_snapshot_preserves_batch_progress(session_factory, monkeypatch, invalid_snapshot):
    user_id = uuid4()
    await create_user(session_factory, user_id)
    commands = tuple(command(title) for title in ("first", "second", "third"))

    async with session_factory() as session:
        tasks = build_task_service(session)
        create = tasks.create_task_idempotently

        async def create_with_bad_response(**kwargs):
            snapshot = await create(**kwargs)
            return invalid_snapshot if kwargs["idempotency_key"] == commands[1].idempotency_key else snapshot

        monkeypatch.setattr(tasks, "create_task_idempotently", create_with_bad_response)
        use_case = CreateTasksAndSchedule(tasks=tasks, scheduling=build_scheduling_service(session))
        result = await use_case(CreateTasksAndScheduleRequest(user_id, commands, auto_request()))

    assert result.status == "unknown"
    assert result.scheduling_state == "not_attempted"
    assert tuple(outcome.state for outcome in result.creations) == ("created", "unknown", "not_attempted")
    assert tuple(outcome.command for outcome in result.creations) == commands
    assert await counts(session_factory, user_id) == (2, 0)
