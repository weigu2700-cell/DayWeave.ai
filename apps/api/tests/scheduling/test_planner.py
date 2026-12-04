from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.modules.planning.domain.engine.models import Reservation, TaskInput
from app.modules.planning.domain.engine.planner import plan_schedule


START = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
TASK = TaskInput(UUID(int=1), 60)


def at(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


@pytest.mark.parametrize(
    ("task", "end", "busy", "expected", "remaining", "status"),
    [
        (TASK, 120, (), [(0, 60)], 0, "complete"),
        (TASK, 90, ((30, 60),), [(0, 30), (60, 90)], 0, "complete"),
        (TASK, 80, ((30, 60),), [(0, 30), (60, 80)], 10, "partial"),
        (replace(TASK, allow_split=False), 90, ((30, 60),), [], 60, "unscheduled"),
        (replace(TASK, earliest_start_at=at(20), deadline_at=at(70)), 120, (), [(20, 70)], 10, "partial"),
        (replace(TASK, preferred_end_at=at(40)), 120, ((20, 40),), [(0, 20), (40, 80)], 0, "complete"),
        (replace(TASK, preferred_end_at=at(90)), 120, (), [(0, 60)], 0, "complete"),
        (replace(TASK, estimated_minutes=35), 60, ((30, 55),), [(0, 30), (55, 60)], 0, "complete"),
        (TASK, 60, ((10, 30),), [(30, 60)], 30, "partial"),
    ],
)
def test_task_allocation(task, end, busy, expected, remaining, status):
    reservations = tuple(Reservation(at(left), at(right)) for left, right in busy)
    result, = plan_schedule([task], START, at(end), reservations)
    assert result.status == status
    assert result.remaining_minutes == remaining
    assert [(block.start, block.end) for block in result.allocations] == [
        (at(left), at(right)) for left, right in expected
    ]


def test_competing_tasks_use_distinct_times_with_stable_order():
    other = replace(TASK, task_id=UUID(int=2), priority=3)
    tasks = [TASK, other]
    reservations = [Reservation(at(30), at(60))]
    result = plan_schedule(tasks, START, at(140), reservations)
    assert result == plan_schedule(reversed(tasks), START, at(140), reservations)
    assert [item.task_id for item in result] == [other.task_id, TASK.task_id]
    assert [item.remaining_minutes for item in result] == [0, 10]
    blocks = sorted((block for item in result for block in item.allocations), key=lambda block: block.start)
    assert all(left.end <= right.start for left, right in zip(blocks, blocks[1:]))
    assert all(block.end <= at(30) or block.start >= at(60) for block in blocks)
    assert tasks == [TASK, other]
    assert reservations == [Reservation(at(30), at(60))]


def test_existing_reservations_reduce_workload_and_are_deduplicated():
    task = replace(TASK, confirmed_minutes=10)
    reservation = Reservation(at(0), at(25), task.task_id)
    result, = plan_schedule([task], START, at(90), [reservation, reservation])
    assert result.remaining_minutes == 0
    block, = result.allocations
    assert (block.start, block.end) == (at(25), at(50))
    assert task.confirmed_minutes == 10


def test_unconfirmed_history_defers_task_but_preserves_its_reservation():
    uncertain = replace(TASK, history_confirmed=False, priority=3)
    other = replace(TASK, task_id=UUID(int=2))
    reservation = Reservation(at(0), at(30), uncertain.task_id)
    blocked, planned = plan_schedule([uncertain, other], START, at(90), [reservation])
    assert (blocked.status, blocked.remaining_minutes, blocked.allocations) == ("history_unconfirmed", None, ())
    assert planned.allocations[0].start == at(30)


def test_naive_dates_are_rejected():
    with pytest.raises(ValueError, match="时区"):
        plan_schedule([TASK], START.replace(tzinfo=None), at(60))
