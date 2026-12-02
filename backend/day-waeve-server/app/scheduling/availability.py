from datetime import datetime

from app.scheduling.intervals import clip_interval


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
