from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.infrastructure.database.models import Task, TaskTimeBlock
from app.modules.planning.domain.engine.constraints import is_schedule_valid


def dt(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 23, hour, minute, tzinfo=timezone.utc)


def make_task(
    *,
    estimated_minutes: int = 90,
    allow_split: bool = False,
    earliest_start_at: datetime | None = dt(9),
    preferred_end_at: datetime | None = dt(15),
    deadline_at: datetime | None = dt(18),
) -> Task:
    return Task(
        id=uuid4(),
        user_id=uuid4(),
        title="测试任务",
        estimated_minutes=estimated_minutes,
        allow_split=allow_split,
        status="pending",
        earliest_start_at=earliest_start_at,
        preferred_end_at=preferred_end_at,
        deadline_at=deadline_at,
    )


def make_block(
    start: datetime, end: datetime, status: str = "scheduled"
) -> TaskTimeBlock:
    return TaskTimeBlock(
        id=uuid4(),
        task_id=uuid4(),
        start_at=start,
        end_at=end,
        status=status,
    )


# 1. 忽略已取消的时间块
def test_cancelled_blocks_are_ignored():
    task = make_task()
    blocks = [
        make_block(dt(9), dt(10), status="cancelled"),
        make_block(dt(10), dt(11), status="cancelled"),
    ]
    assert is_schedule_valid(task, blocks) is True


# 2. 没有有效时间块返回 True
def test_no_valid_blocks_returns_true():
    task = make_task()
    assert is_schedule_valid(task, []) is True


# 3. 有效时间块总时长必须等于 estimated_minutes
def test_total_duration_must_match_estimated_minutes():
    task = make_task(estimated_minutes=90)
    assert is_schedule_valid(task, [make_block(dt(9), dt(10, 30))]) is True
    assert is_schedule_valid(task, [make_block(dt(9), dt(10))]) is False
    assert is_schedule_valid(task, [make_block(dt(9), dt(11))]) is False


def test_split_blocks_total_duration():
    task = make_task(estimated_minutes=90, allow_split=True)
    blocks = [
        make_block(dt(9), dt(9, 30)),
        make_block(dt(10), dt(11)),
    ]
    assert is_schedule_valid(task, blocks) is True


# 4. 不允许拆分时最多一个有效时间块
def test_no_split_allows_only_one_block():
    task = make_task(estimated_minutes=90, allow_split=False)
    blocks = [
        make_block(dt(9), dt(9, 30)),
        make_block(dt(10), dt(11)),
    ]
    assert is_schedule_valid(task, blocks) is False


def test_split_allows_multiple_blocks():
    task = make_task(estimated_minutes=90, allow_split=True)
    blocks = [
        make_block(dt(9), dt(9, 30)),
        make_block(dt(10), dt(11)),
    ]
    assert is_schedule_valid(task, blocks) is True


# 5. 所有时间块必须满足最早开始和截止时间约束
def test_block_before_earliest_start_rejected():
    task = make_task(earliest_start_at=dt(9))
    assert is_schedule_valid(task, [make_block(dt(8), dt(9, 30))]) is False


def test_block_after_deadline_rejected():
    task = make_task(deadline_at=dt(18))
    assert is_schedule_valid(task, [make_block(dt(17), dt(18, 30))]) is False


def test_block_at_boundaries_is_valid():
    task = make_task(earliest_start_at=dt(9), deadline_at=dt(18))
    assert is_schedule_valid(task, [make_block(dt(9), dt(10, 30))]) is True
    assert is_schedule_valid(task, [make_block(dt(16, 30), dt(18))]) is True


# 6. 不使用 preferred_end_at 判断排程是否合法
def test_preferred_end_at_is_ignored():
    task = make_task(
        preferred_end_at=dt(10),
        deadline_at=dt(18),
    )
    # 块结束时间晚于期望完成时间，但在截止时间之内：仍然合法
    assert is_schedule_valid(task, [make_block(dt(14), dt(15, 30))]) is True


# 7. 不修改传入对象
def test_does_not_mutate_inputs():
    task = make_task(estimated_minutes=90, allow_split=True)
    original_time = task.updated_at
    block = make_block(dt(9), dt(10, 30))
    original_start, original_end, original_status = (
        block.start_at, block.end_at, block.status
    )

    assert is_schedule_valid(task, [block]) is True

    assert task.updated_at == original_time
    assert block.start_at == original_start
    assert block.end_at == original_end
    assert block.status == original_status
