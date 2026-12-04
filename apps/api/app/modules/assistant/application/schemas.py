from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.modules.planning.application.task_scheduling_schemas import TaskPlanningWindow


class AgentRunRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message: str = Field(

        min_length=1,
        max_length=2000,
    )
    planning: TaskPlanningWindow = Field(...)

class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: UUID
    status: AgentRunStatus
    stop_reason: AgentStopReason
    text: str | None = None
    business_state: Literal["not_attempted","reported","unknown"]
    business_result: dict | None = None