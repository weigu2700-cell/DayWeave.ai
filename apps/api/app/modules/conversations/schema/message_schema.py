from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints


MessageRole = Literal["user", "assistant"]
MessageContent = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    content: MessageContent
    conversation_id: UUID


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    sequence: int = Field(ge=1)
    role: MessageRole
    content: str | None

    run_id: UUID | None
    run_status: str | None
    stop_reason: str | None
    business_state: Literal["not_attempted", "reported", "unknown"] | None
    business_result: dict[str, object] | None

    created_at: AwareDatetime
    updated_at: AwareDatetime
