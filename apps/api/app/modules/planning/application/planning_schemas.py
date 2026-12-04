from uuid import UUID
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from app.modules.tasks.application.task_schemas import TaskTitle


class TimeRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_at <= self.start_at:
            raise ValueError("结束时间必须晚于开始时间")
        return self


class CalendarEventCreate(TimeRange):
    title: TaskTitle
    description: str | None = Field(default=None, max_length=500)


class CalendarEventUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: TaskTitle | None = None
    description: str | None = Field(default=None, max_length=500)
    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("更新请求不能为空")
        for key in ("title", "start_at", "end_at"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} 不能为 null")
        return self


class CalendarEventResponse(CalendarEventCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID


class CalendarEventReplanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: CalendarEventCreate
    window: TimeRange
    availability: list[TimeRange]


class ReplannedTaskWorkload(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: UUID
    reserved_minutes: int
    allocated_minutes: int
    unallocated_minutes: int | None
    coverage: str
    reason: str | None


class CalendarEventReplanResponse(BaseModel):
    event: CalendarEventResponse
    cancelled_block_ids: tuple[UUID, ...]
    new_block_ids: tuple[UUID, ...]
    workloads: tuple[ReplannedTaskWorkload, ...]
