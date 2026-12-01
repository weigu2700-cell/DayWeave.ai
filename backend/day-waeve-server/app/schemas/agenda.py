from datetime import timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, AwareDatetime, model_validator


class AgendaItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: Literal["task_block", "calendar_event"]
    title: str
    start_time: AwareDatetime
    end_time: AwareDatetime
    task_id: UUID | None = None
    task_status: str | None = None

class AgendaItemRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    windows_start:AwareDatetime
    windows_end:AwareDatetime

    @model_validator(mode="after")
    def validate_window(self) -> Self:
        if self.windows_start >= self.windows_end:
            raise ValueError("开始时间必须早于结束时间")

        if self.windows_end - self.windows_start > timedelta(days=8):
            raise ValueError("查询范围不能超过8天")

        return self