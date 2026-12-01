from datetime import datetime
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    model_validator,
)


class ScheduleTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_start: AwareDatetime
    window_end: AwareDatetime

    @model_validator(mode="after")
    def validate_window(self):
        if self.window_start >= self.window_end:
            raise ValueError("排程窗口结束时间必须晚于开始时间")
        return self


class TaskTimeBlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    start_at: AwareDatetime
    end_at: AwareDatetime
    status: str