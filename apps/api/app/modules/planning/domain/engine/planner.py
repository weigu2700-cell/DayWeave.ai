from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import overload
from uuid import UUID

from app.modules.planning.domain.engine.allocator import allocate, allocate_task
from app.modules.planning.domain.engine.availability import candidate_slots, consume_slot, intersect_slots
from app.modules.planning.domain.engine.intervals import find_free_slots, merge_intervals
from app.modules.planning.domain.engine.models import (
    Allocation, Coverage, ExistingBlock, PlannedBlock, Reason, Reservation, SchedulingInput,
    SchedulingPlan, SchedulingTask, TaskInput, TaskPlan, TaskSchedulingSummary, TimeRange,
)
from app.modules.planning.domain.engine.prioritization import priority_key, scheduling_priority_key
from app.modules.planning.domain.engine.workload import calculate_workload, remaining_minutes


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


def _plan_legacy(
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


def _range(value: TimeRange) -> tuple[datetime, datetime]:
    start, end = _utc(value.start_at), _utc(value.end_at)
    if start >= end:
        raise ValueError("时间区间的结束必须晚于开始")
    return start, end


def _task_snapshot(task: SchedulingTask) -> SchedulingTask:
    if type(task.estimated_minutes) is not int or task.estimated_minutes <= 0:
        raise ValueError("预计时长必须为正整数")
    if type(task.priority) is not int or task.priority not in (1, 2, 3):
        raise ValueError("优先级必须介于 1 和 3")
    if task.status not in ("pending", "in_progress", "completed", "cancelled"):
        raise ValueError("任务状态不合法")
    snapshot = replace(
        task,
        created_at=_utc(task.created_at),
        earliest_start_at=_utc(task.earliest_start_at) if task.earliest_start_at is not None else None,
        deadline_at=_utc(task.deadline_at) if task.deadline_at is not None else None,
        preferred_end_at=_utc(task.preferred_end_at) if task.preferred_end_at is not None else None,
    )
    if snapshot.earliest_start_at is not None and snapshot.deadline_at is not None:
        if snapshot.earliest_start_at >= snapshot.deadline_at:
            raise ValueError("截止必须晚于最早开始")
    return snapshot


def _plan_snapshot(request: SchedulingInput) -> SchedulingPlan:
    minimum = request.policy.min_block_minutes
    if type(minimum) is not int or minimum <= 0:
        raise ValueError("最小拆分时长必须为正整数")
    now = _utc(request.now)
    start, end = _range(request.window)
    start = max(now, start)
    available = merge_intervals([_range(window) for window in request.availability])
    occupied = [_range(event) for event in request.calendar_busy]
    by_task: dict[UUID, list[ExistingBlock]] = defaultdict(list)
    for block in request.existing_blocks:
        left, right = _range(block.time_range)
        if block.status not in ("scheduled", "completed", "cancelled"):
            raise ValueError("时间块状态不合法")
        if block.status != "cancelled":
            occupied.append((left, right))
            by_task[block.task_id].append(replace(block, time_range=TimeRange(left, right)))

    ordered = sorted((_task_snapshot(task) for task in request.tasks), key=scheduling_priority_key)
    if len({task.task_id for task in ordered}) != len(ordered):
        raise ValueError("任务 ID 不可重复")
    free = intersect_slots(available, find_free_slots(start, end, occupied)) if start < end else []
    planned: list[PlannedBlock] = []
    summaries: list[TaskSchedulingSummary] = []
    for task in ordered:
        completed, reserved, reservations, unknown = calculate_workload(by_task[task.task_id], now)
        if completed + reserved > task.estimated_minutes:
            raise ValueError(f"已完成与预留工作量超过任务预计时长: {task.task_id}")
        remaining = task.estimated_minutes - completed - reserved
        coverage: Coverage
        reason: Reason | None = None
        blocks: list[tuple[datetime, datetime]] = []
        if unknown:
            coverage, reason = "needs_confirmation", "unconfirmed_execution"
        elif task.status in ("completed", "cancelled"):
            coverage, reason = "terminal", "terminal_task"
        elif not task.allow_split and reservations and (remaining or reservations > 1):
            coverage, reason = "unscheduled", "incompatible_reservation"
        elif remaining == 0:
            coverage = "complete"
        else:
            earliest = max(start, task.earliest_start_at or start)
            deadline = min(end, task.deadline_at or end)
            preferred = min(deadline, task.preferred_end_at or deadline)
            preferred_slots = candidate_slots(free, earliest, preferred) if preferred < deadline else None
            blocks, remaining = allocate_task(
                candidate_slots(free, earliest, deadline), preferred_slots, remaining,
                allow_split=task.allow_split, min_block_minutes=minimum,
            )
            if remaining == 0:
                coverage = "complete"
            else:
                coverage = "partial" if blocks else "unscheduled"
                reason = "insufficient_capacity" if task.allow_split else "no_contiguous_slot"

        if blocks:
            # 选定方案后一次性扣除，试算不改变可用区间。
            free = intersect_slots(free, find_free_slots(start, end, blocks))
        planned.extend(PlannedBlock(task.task_id, left, right) for left, right in blocks)
        allocated = sum((right - left) // timedelta(minutes=1) for left, right in blocks)
        summaries.append(TaskSchedulingSummary(
            task.task_id, completed, reserved, allocated, None if unknown else remaining, coverage, reason,
        ))
    return SchedulingPlan(tuple(planned), tuple(summaries))

@overload
def plan_schedule(tasks: SchedulingInput) -> SchedulingPlan: ...


@overload
def plan_schedule(
    tasks: Iterable[TaskInput],
    window_start: datetime,
    window_end: datetime,
    reservations: Iterable[Reservation] = (),
    *,
    min_split_minutes: int = 15,
) -> tuple[TaskPlan, ...]: ...


def plan_schedule(
    tasks: SchedulingInput | Iterable[TaskInput],
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    reservations: Iterable[Reservation] = (),
    *,
    min_split_minutes: int = 15,
) -> SchedulingPlan | tuple[TaskPlan, ...]:
    """计算候选方案。旧版调用保留上一轮纯计算接口和策略。"""
    if isinstance(tasks, SchedulingInput):
        if window_start is not None or window_end is not None or reservations != () or min_split_minutes != 15:
            raise TypeError("SchedulingInput 调用须通过快照提供排程参数")
        return _plan_snapshot(tasks)
    if window_start is None or window_end is None:
        raise TypeError("旧版调用必须提供规划窗口")
    return _plan_legacy(tasks, window_start, window_end, reservations, min_split_minutes=min_split_minutes)
