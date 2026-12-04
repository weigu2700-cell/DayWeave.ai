from datetime import datetime

from app.modules.planning.domain.engine.intervals import clip_interval


def candidate_slots(
    free: list[tuple[datetime, datetime]], start: datetime, end: datetime,
) -> list[tuple[datetime, datetime]]:
    if start >= end:
        return []
    return [slot for left, right in free if (slot := clip_interval(start, end, left, right)) is not None]


def consume_slot(
    free: list[tuple[datetime, datetime]], start: datetime, end: datetime,
) -> list[tuple[datetime, datetime]]:
    remaining = []
    for left, right in free:
        if end <= left or right <= start:
            remaining.append((left, right))
        else:
            if left < start:
                remaining.append((left, start))
            if end < right:
                remaining.append((end, right))
    return remaining


def intersect_slots(
    left: list[tuple[datetime, datetime]], right: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    """求两个有序、内部无重叠的区间序列的交集。"""
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        start, end = left[i]
        other_start, other_end = right[j]
        overlap = clip_interval(start, end, other_start, other_end)
        if overlap is not None:
            result.append(overlap)
        if end <= other_end:
            i += 1
        if other_end <= end:
            j += 1
    return result
