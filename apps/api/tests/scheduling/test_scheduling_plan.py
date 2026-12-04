from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.modules.planning.domain.engine.models import (
    ExistingBlock, SchedulingInput, SchedulingPolicy, SchedulingTask, TimeRange,
)
from app.modules.planning.domain.engine.planner import plan_schedule


BASE = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
TASK = SchedulingTask(UUID(int=1), 60, BASE, True)


def at(minutes: int) -> datetime:
    return BASE + timedelta(minutes=minutes)


def span(start: int, end: int) -> TimeRange:
    return TimeRange(at(start), at(end))


def request(*slots: TimeRange, **changes) -> SchedulingInput:
    return replace(SchedulingInput(BASE, span(-120, 200), slots, (TASK,)), **changes)


@pytest.mark.parametrize(
    ("slots", "task", "expected", "remaining", "coverage"),
    [
        ((span(0, 30), span(60, 130)), TASK, [(60, 120)], 0, "complete"),
        ((span(0, 30), span(60, 90)), TASK, [(0, 30), (60, 90)], 0, "complete"),
        ((span(0, 30), span(60, 100)), replace(TASK, estimated_minutes=90), [(0, 30), (60, 100)], 20, "partial"),
        ((span(0, 30), span(60, 90)), replace(TASK, allow_split=False), [], 60, "unscheduled"),
        ((span(0, 130),), replace(TASK, earliest_start_at=at(20), deadline_at=at(70)), [(20, 70)], 10, "partial"),
        ((span(0, 30), span(60, 130)), replace(TASK, preferred_end_at=at(45)), [(60, 120)], 0, "complete"),
        ((span(0, 30), span(40, 70), span(80, 150)), replace(TASK, preferred_end_at=at(75)), [(0, 30), (40, 70)], 0, "complete"),
        ((span(0, 20), span(40, 70)), TASK, [(40, 70)], 30, "partial"),
        ((span(0, 30), span(50, 55)), replace(TASK, estimated_minutes=35), [(0, 30), (50, 55)], 0, "complete"),
    ],
)
def test_allocation_policies(slots, task, expected, remaining, coverage):
    plan = plan_schedule(request(*slots, tasks=(task,)))
    summary, = plan.summaries
    assert [(b.start_at, b.end_at) for b in plan.blocks] == [(at(a), at(b)) for a, b in expected]
    assert (summary.unallocated_minutes, summary.coverage) == (remaining, coverage)
    assert summary.allocated_minutes == sum(b - a for a, b in expected)


def test_combines_availability_and_respects_now_calendar_and_boundaries():
    data = request(span(-30, 40), span(40, 110), calendar_busy=(span(30, 50),))
    plan = plan_schedule(data)
    block, = plan.blocks
    assert (block.start_at, block.end_at) == (at(50), at(110))
    custom = request(span(-30, 10), span(30, 80), policy=SchedulingPolicy(10))
    assert [(b.start_at, b.end_at) for b in plan_schedule(custom).blocks] == [
        (at(0), at(10)), (at(30), at(80)),
    ]


def test_completed_cancelled_and_outside_window_reservations():
    history = (
        ExistingBlock(TASK.task_id, span(-180, -160), "completed"),
        ExistingBlock(TASK.task_id, span(210, 230), "scheduled"),
        ExistingBlock(TASK.task_id, span(0, 60), "cancelled"),
    )
    plan = plan_schedule(request(span(0, 60), existing_blocks=history))
    summary, = plan.summaries
    assert (summary.completed_minutes, summary.reserved_minutes, summary.allocated_minutes) == (20, 20, 20)
    assert plan.blocks[0].start_at == BASE
    assert plan.blocks[0].end_at == at(20)


def test_ongoing_reservation_and_unknown_history():
    running = ExistingBlock(TASK.task_id, span(-10, 20), "scheduled")
    result = plan_schedule(request(span(0, 90), existing_blocks=(running,)))
    assert result.summaries[0].reserved_minutes == 30
    assert result.blocks[0].start_at == at(20)
    old = ExistingBlock(TASK.task_id, span(-50, 0), "scheduled")
    result = plan_schedule(request(span(0, 90), existing_blocks=(old,)))
    assert result.blocks == ()
    assert result.summaries[0].coverage == "needs_confirmation"
    assert result.summaries[0].reason == "unconfirmed_execution"
    assert result.summaries[0].unallocated_minutes is None


def test_non_split_reservation_cannot_be_extended_with_another_block():
    block = ExistingBlock(TASK.task_id, span(0, 30), "scheduled")
    data = request(span(0, 120), tasks=(replace(TASK, allow_split=False),), existing_blocks=(block,))
    result = plan_schedule(data)
    assert result.blocks == ()
    assert result.summaries[0].reason == "incompatible_reservation"
    assert result.summaries[0].unallocated_minutes == 30


@pytest.mark.parametrize("status", ["completed", "cancelled"])
def test_terminal_tasks(status):
    result = plan_schedule(request(span(0, 100), tasks=(replace(TASK, status=status),)))
    assert result.blocks == ()
    assert result.summaries[0].reason == "terminal_task"


def test_stable_order_uses_all_tiebreakers_and_does_not_mutate_inputs():
    seed = replace(TASK, estimated_minutes=10, deadline_at=at(150), preferred_end_at=at(120))
    tasks = (
        replace(seed, task_id=UUID(int=9), deadline_at=None, priority=3),
        replace(seed, task_id=UUID(int=8), priority=1),
        replace(seed, task_id=UUID(int=7), preferred_end_at=None),
        replace(seed, task_id=UUID(int=6), created_at=at(-2)),
        replace(seed, task_id=UUID(int=5), created_at=at(-2)),
        replace(seed, task_id=UUID(int=4), preferred_end_at=at(110)),
        replace(seed, task_id=UUID(int=3), priority=3),
        replace(seed, task_id=UUID(int=2), deadline_at=at(140)),
    )
    data = request(span(0, 100), calendar_busy=(span(40, 60),), tasks=tasks)
    result = plan_schedule(data)
    assert [s.task_id.int for s in result.summaries] == [2, 3, 4, 5, 6, 7, 8, 9]
    assert result == plan_schedule(replace(data, tasks=tuple(reversed(tasks))))
    assert result == plan_schedule(data)
    assert all(a.end_at <= b.start_at for a, b in zip(result.blocks, result.blocks[1:]))
    assert all(b.end_at <= at(40) or b.start_at >= at(60) for b in result.blocks)
    assert sum(s.allocated_minutes for s in result.summaries) == 80
    assert data.tasks == tasks
    with pytest.raises(FrozenInstanceError):
        setattr(data, "now", at(1))


def test_mixed_offsets_and_exact_seconds_without_rounding_up():
    asia = timezone(timedelta(hours=8))
    precise = TimeRange(at(0).astimezone(asia), at(59) + timedelta(seconds=59))
    plan = plan_schedule(request(precise))
    block, = plan.blocks
    assert block.start_at.tzinfo == timezone.utc
    assert block.end_at == at(59)
    assert plan.summaries[0].unallocated_minutes == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"now": BASE.replace(tzinfo=None)},
        {"window": span(0, 0)},
        {"availability": (span(10, 5),)},
        {"calendar_busy": (TimeRange(BASE.replace(tzinfo=None), at(10)),)},
        {"tasks": (TASK, TASK)},
        {"tasks": (replace(TASK, estimated_minutes=0),)},
        {"tasks": (replace(TASK, earliest_start_at=at(30), deadline_at=at(20)),)},
        {"policy": SchedulingPolicy(0)},
        {"existing_blocks": (ExistingBlock(TASK.task_id, span(0, 61), "scheduled"),)},
        {"existing_blocks": (ExistingBlock(TASK.task_id, TimeRange(BASE, at(30) + timedelta(seconds=1)), "scheduled"),)},
        {"existing_blocks": (
            ExistingBlock(TASK.task_id, span(0, 20), "scheduled"),
            ExistingBlock(TASK.task_id, span(10, 30), "scheduled"),
        )},
    ],
)
def test_invalid_snapshots(changes):
    data = replace(request(span(0, 100)), **changes)
    with pytest.raises(ValueError):
        plan_schedule(data)


def test_elapsed_window_returns_no_blocks():
    plan = plan_schedule(request(span(-120, 0), window=span(-120, 0)))
    assert not plan.blocks
    assert plan.summaries[0].unallocated_minutes == 60


def test_ten_hour_task_keeps_all_available_minutes_as_partial_plan():
    """干净上下文下 10 小时任务按部分排程规则保留全部可用容量。"""
    task = replace(TASK, estimated_minutes=600, allow_split=True)
    plan = plan_schedule(
        SchedulingInput(BASE, span(-120, 900), (span(0, 180), span(240, 480)), (task,))
    )

    summary = plan.summaries[0]
    assert summary.allocated_minutes == 420
    assert summary.unallocated_minutes == 180
    assert summary.coverage == "partial"
    assert summary.reason == "insufficient_capacity"
    assert len(plan.blocks) == 2


def test_ten_hour_task_with_occupied_capacity_is_unscheduled():
    """体验记录中 unscheduled 的根因：前序任务已占满可用时间，而非规则缺陷。"""
    task = replace(TASK, estimated_minutes=600, allow_split=True)
    plan = plan_schedule(
        SchedulingInput(
            BASE,
            span(-120, 900),
            (span(0, 180), span(240, 480)),
            (task,),
            calendar_busy=(span(0, 180), span(240, 480)),
        )
    )

    summary = plan.summaries[0]
    assert summary.allocated_minutes == 0
    assert summary.unallocated_minutes == 600
    assert summary.coverage == "unscheduled"
    assert summary.reason == "insufficient_capacity"
    assert plan.blocks == ()
