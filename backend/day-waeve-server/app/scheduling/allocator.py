from datetime import datetime, timedelta

from app.scheduling.constraints import find_earliest_slot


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
