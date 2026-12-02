from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

from app.scheduling.allocator import allocate
from app.scheduling.availability import candidate_slots, consume_slot
from app.scheduling.intervals import find_free_slots
from app.scheduling.models import Allocation, Reservation, TaskInput, TaskPlan
from app.scheduling.prioritization import priority_key
from app.scheduling.workload import remaining_minutes


def _utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("排程时间必须带时区")
    return value.astimezone(timezone.utc)


def _normalize_task(task: TaskInput) -> TaskInput:
    if type(task.estimated_minutes) is not int or task.estimated_minutes <= 0:
        raise ValueError("预计时长必须为正整数")
    if type(task.confirmed_minutes) is not int or task.confirmed_minutes < 0:
        raise ValueError("已确认时长必须为非负整数")
    return replace(
        task,
        earliest_start_at=_utc(task.earliest_start_at) if task.earliest_start_at else None,
        deadline_at=_utc(task.deadline_at) if task.deadline_at else None,
        preferred_end_at=_utc(task.preferred_end_at) if task.preferred_end_at else None,
    )


def plan_schedule(
    tasks: Iterable[TaskInput],
    window_start: datetime,
    window_end: datetime,
    reservations: Iterable[Reservation] = (),
    *,
    min_split_minutes: int = 15,
) -> tuple[TaskPlan, ...]:
    """计算候选排程。每个区间采用左闭右开边界，输出时间统一为 UTC。"""
    if type(min_split_minutes) is not int or min_split_minutes <= 0:
        raise ValueError("最小拆分时长必须为正整数")
    start, end = _utc(window_start), _utc(window_end)
    occupied = [Reservation(_utc(item.start), _utc(item.end), item.task_id) for item in reservations]
    free = find_free_slots(start, end, [(block.start, block.end) for block in occupied])
    by_task: dict[UUID, list[Reservation]] = defaultdict(list)
    for reservation in occupied:
        if reservation.task_id is not None:
            by_task[reservation.task_id].append(reservation)

    ordered = sorted((_normalize_task(task) for task in tasks), key=priority_key)
    if len({task.task_id for task in ordered}) != len(ordered):
        raise ValueError("任务 ID 不可重复")

    plans = []
    for task in ordered:
        minutes = remaining_minutes(task, by_task[task.task_id])
        if minutes is None:
            plans.append(TaskPlan(task.task_id, (), None, "history_unconfirmed"))
            continue
        if minutes == 0:
            plans.append(TaskPlan(task.task_id, (), 0, "complete"))
            continue

        earliest = max(start, task.earliest_start_at or start)
        deadline = min(end, task.deadline_at or end)
        options = dict(allow_split=task.allow_split, min_split_minutes=min_split_minutes)
        preferred = min(deadline, task.preferred_end_at or deadline)
        blocks, remaining = allocate(candidate_slots(free, earliest, preferred), minutes, **options)
        if remaining and preferred < deadline:
            blocks, remaining = allocate(candidate_slots(free, earliest, deadline), minutes, **options)

        for left, right in blocks:
            free = consume_slot(free, left, right)
        allocations = tuple(Allocation(task.task_id, left, right) for left, right in blocks)
        status = "complete" if remaining == 0 else "partial" if allocations else "unscheduled"
        plans.append(TaskPlan(task.task_id, allocations, remaining, status))
    return tuple(plans)
