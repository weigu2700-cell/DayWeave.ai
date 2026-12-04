from datetime import datetime, timedelta

from app.modules.planning.domain.engine.constraints import find_earliest_slot


def allocate(
    slots: list[tuple[datetime, datetime]],
    minutes: int,
    *,
    allow_split: bool,
    min_split_minutes: int,
) -> tuple[list[tuple[datetime, datetime]], int]:
    if not allow_split:
        slot = find_earliest_slot(slots, minutes)
        return ([slot], 0) if slot else ([], minutes)

    blocks = []
    remaining = minutes
    minute = timedelta(minutes=1)
    for start, end in slots:
        length = min((end - start) // minute, remaining)
        if length <= 0 or (length < min_split_minutes and length < remaining):
            continue
        blocks.append((start, start + minute * length))
        remaining -= length
        if remaining == 0:
            break
    return blocks, remaining


def allocate_task(
    hard_slots: list[tuple[datetime, datetime]],
    preferred_slots: list[tuple[datetime, datetime]] | None,
    minutes: int,
    *,
    allow_split: bool,
    min_block_minutes: int,
) -> tuple[list[tuple[datetime, datetime]], int]:
    minute = timedelta(minutes=1)
    for slots in (preferred_slots, hard_slots):
        if slots is None:
            continue
        # 先比较容量，避免向 datetime 加上无法容纳的时长。
        fits = [slot for slot in slots if (slot[1] - slot[0]) // minute >= minutes]
        continuous = find_earliest_slot(fits, minutes)
        if continuous is not None:
            return [continuous], 0
        if allow_split:
            blocks, remaining = allocate(
                slots, minutes, allow_split=True, min_split_minutes=min_block_minutes,
            )
            if remaining == 0 or slots is hard_slots:
                return blocks, remaining
    return [], minutes
