from datetime import timedelta

from app.scheduling.intervals import merge_intervals
from app.scheduling.models import Reservation, TaskInput


def remaining_minutes(task: TaskInput, reservations: list[Reservation]) -> int | None:
    if not task.history_confirmed:
        return None
    intervals = merge_intervals([(block.start, block.end) for block in reservations])
    reserved = sum((end - start for start, end in intervals), timedelta())
    # 秒级已有安排按整分钟向下折算，避免多抵扣工作量。
    return max(0, task.estimated_minutes - task.confirmed_minutes - reserved // timedelta(minutes=1))
