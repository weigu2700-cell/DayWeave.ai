from datetime import datetime


def intervals_overlap(
        start_a: datetime, end_a: datetime,
        start_b: datetime, end_b: datetime
) -> bool:
    return start_a < end_b and end_a > start_b


def find_conflicts(
        candidate_start: datetime, candidate_end: datetime,
        occupied_intervals: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:

    results: list[tuple[datetime, datetime]] = []

    for start, end in occupied_intervals:
        if intervals_overlap(start, end, candidate_start, candidate_end):
            results.append((start, end))

    return results


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []

    ordered = sorted(intervals, key=lambda x: x[0])
    results = []

    for start, end in ordered:
        if not results:
            results.append((start, end))
            continue

        previous_start, previous_end = results[-1]

        if previous_end >= start:
            results[-1] = (
                previous_start,
                max(previous_end, end),
            )
        else:
            results.append((start, end))

    return results


def find_free_slots(
    window_start: datetime, window_end: datetime,
    occupied_intervals: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:

    if window_start >= window_end:
        raise ValueError("时间窗口不合法")

    clipped_busy = []

    for start, end in occupied_intervals:
        clipped = clip_interval(
            window_start,
            window_end,
            start,
            end,
        )

        if clipped is not None:
            clipped_busy.append(clipped)

    merged_busy = merge_intervals(clipped_busy)

    free_slots: list[tuple[datetime, datetime]] = []
    cursor = window_start

    for start, end in merged_busy:

        if start > cursor:
            free_slots.append((cursor, start))

        cursor = max(cursor, end)

    if cursor < window_end:
        free_slots.append((cursor, window_end))

    return free_slots


def clip_interval(
    window_start: datetime, window_end: datetime,
    busy_start: datetime, busy_end: datetime,
) -> tuple[datetime, datetime] | None:
    if window_start >= window_end:
        raise ValueError("时间窗口不合法")
    if busy_start >= busy_end:
        raise ValueError("占用时间不合法")

    clipped_start = max(window_start, busy_start)
    clipped_end = min(window_end, busy_end)

    if clipped_start < clipped_end:
        return clipped_start, clipped_end
    return None
