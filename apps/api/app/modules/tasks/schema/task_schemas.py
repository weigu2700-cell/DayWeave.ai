
from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)


TaskTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle = Field(
        description="任务标题",
    )

    description: str | None = Field(
        default=None,
        max_length=500,
        description="任务描述",
    )

    estimated_minutes: int = Field(
        gt=0,
        description="预计完成时长（分钟）",
    )

    priority: int = Field(
        default=2,
        ge=1,
        le=3,
        description="任务优先级：1低、2普通、3高",
    )

    allow_split: bool = Field(
        default=False,
        description="是否允许拆分任务",
    )

    earliest_start_at: AwareDatetime | None = Field(
        default=None,
        description="最早开始时间",
    )

    preferred_end_at: AwareDatetime | None = Field(
        default=None,
        description="期望完成时间（软约束）",
    )

    deadline_at: AwareDatetime | None = Field(
        default=None,
        description="强制截止时间（硬约束）",
    )


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID

    title: str
    description: str | None
    estimated_minutes: int

    priority: int
    allow_split: bool
    status: str

    earliest_start_at: AwareDatetime | None
    preferred_end_at: AwareDatetime | None
    deadline_at: AwareDatetime | None

    created_at: datetime
    updated_at: datetime

class TaskUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle | None = Field(
        default=None,
        description="任务标题，传入时不能为 null 或空字符串",
    )
    description: str | None = Field(
        default=None,
        max_length=500,
        description="任务描述，可显式传入 null 以清空",
    )
    priority: int | None = Field(
        default=None,
        strict=True,
        ge=1,
        le=3,
        description="任务优先级：1低、2普通、3高；传入时不能为 null",
    )
    estimated_minutes: int | None = Field(
        default=None,
        strict=True,
        gt=0,
        description="预计时长（分钟），传入时必须为正整数",
    )
    allow_split: bool | None = Field(
        default=None,
        strict=True,
        description="是否允许拆分，传入时不能为 null",
    )
    earliest_start_at: AwareDatetime | None = Field(
        default=None,
        description="最早开始时间，可显式传入 null",
    )
    preferred_end_at: AwareDatetime | None = Field(
        default=None,
        description="期望完成时间，可显式传入 null",
    )
    deadline_at: AwareDatetime | None = Field(
        default=None,
        description="截止时间，可显式传入 null 以清空",
    )

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        fields = self.model_fields_set
        if not fields:
            raise ValueError("更新请求不能为空")
        for name in ("title", "priority", "estimated_minutes", "allow_split"):
            if name in fields and getattr(self, name) is None:
                raise ValueError(f"{name} 不能为 null")
        return self


class TaskConstraintsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimated_minutes: int | None = Field(
        default=None,
        strict=True,
        gt=0,
    )

    earliest_start_at: AwareDatetime | None = Field(default=None)
    preferred_end_at: AwareDatetime | None = Field(default=None)
    deadline_at: AwareDatetime | None = Field(default=None)

    allow_split: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        fields = self.model_fields_set
        if not fields:
            raise ValueError("更新请求不能为空")
        if "estimated_minutes" in fields and self.estimated_minutes is None :
            raise ValueError("estimated_minutes 不能为空")
        if "allow_split" in fields and self.allow_split is None :
            raise ValueError("allowed_split 不能为空")
        return self

class TaskConstraintsUpdateResponse(BaseModel):
    task: TaskResponse
    schedule_invalidated: bool
    cancelled_block_ids: list[UUID]

class TaskBasicUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle | None = None
    description: str | None = Field(default=None, max_length=500)
    priority: int | None = Field(default=None, strict=True, ge=1, le=3)

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("更新请求不能为空")
        for name in ("title", "priority"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} 不能为 null")
        return self


class TaskListItem(TaskResponse):
    scheduled_block_id: UUID | None
