from datetime import datetime, timedelta

from app.modules.planning.domain.engine.intervals import merge_intervals
from app.modules.planning.domain.engine.models import ExistingBlock, Reservation, TaskInput


def remaining_minutes(task: TaskInput, reservations: list[Reservation]) -> int | None:
    if not task.history_confirmed:
        return None
    intervals = merge_intervals([(block.start, block.end) for block in reservations])
    reserved = sum((end - start for start, end in intervals), timedelta())
    # 秒级已有安排按整分钟向下折算，避免多抵扣工作量。
    return max(0, task.estimated_minutes - task.confirmed_minutes - reserved // timedelta(minutes=1))


def calculate_workload(
    blocks: list[ExistingBlock], now: datetime,
) -> tuple[int, int, int, bool]:
    """返回完成分钟、预留分钟、预留块数以及是否有未确认历史。"""
    completed = reserved = reserved_count = 0
    unknown = False
    previous_end = None
    minute = timedelta(minutes=1)
    for block in sorted(blocks, key=lambda block: block.time_range.start_at):
        if block.status == "cancelled":
            continue
        start, end = block.time_range.start_at, block.time_range.end_at
        if previous_end is not None and start < previous_end:
            raise ValueError(f"同一任务的有效时间块重叠: {block.task_id}")
        previous_end = end
        if block.status == "scheduled" and end <= now:
            unknown = True
            continue
        duration, remainder = divmod(end - start, minute)
        if remainder:
            raise ValueError(f"有效工作量必须是整分钟: {block.task_id}")
        if block.status == "completed":
            completed += duration
        else:
            reserved += duration
            reserved_count += 1
    return completed, reserved, reserved_count, unknown
