from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)

from app.modules.conversations.schema.message_schema import MessageRead

ConversationTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]


class ConversationCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    title: ConversationTitle = Field(default="新对话")
    user_id: UUID


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID
    title: ConversationTitle


class ConversationList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    created_at: AwareDatetime
    updated_at: AwareDatetime

class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    created_at: AwareDatetime
    updated_at: AwareDatetime
    messages: list[MessageRead]