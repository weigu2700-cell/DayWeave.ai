from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.planning.application.create_tasks_models import SchedulingState
from app.modules.planning.application.planning_schemas import TimeRange
from app.modules.tasks.application.task_schemas import TaskCreate
from app.modules.planning.domain.engine.models import Coverage


class TaskPlanningWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window: TimeRange
    availability: tuple[TimeRange, ...]


class CreateTaskAndScheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: TaskCreate
    planning: TaskPlanningWindow | None = None


class TaskSchedulingResponse(BaseModel):
    state: SchedulingState
    reason: str | None = None
    coverage: Coverage | None = None
    allocated_minutes: int | None = None
    unallocated_minutes: int | None = None
    block_ids: tuple[UUID, ...] = ()


class CreateTaskAndScheduleResponse(BaseModel):
    task_id: UUID
    scheduling: TaskSchedulingResponse
