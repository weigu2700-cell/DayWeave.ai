from app.modules.conversations.application.models import BeginRunResult, FinishRunRequest
from typing import Protocol
from uuid import UUID

from app.modules.conversations.model.conversation import Conversation
from app.modules.conversations.model.message import Message
from app.modules.conversations.schema.conversation_schema import (
    ConversationCreate,
    ConversationUpdate,
)
from app.modules.conversations.schema.message_schema import MessageCreate


class ConversationProtocol(Protocol):

    async def create_conversation(
            self,
            user_id: UUID,
            request: ConversationCreate,
    ) -> Conversation:
        ...

    async def update_conversation(
            self,
            user_id: UUID,
            request: ConversationUpdate,
    ) -> Conversation:
        ...

    async def list_conversations(
            self,
            user_id: UUID
    ) -> list[Conversation]:
        ...

    async def get_conversation(
            self,
            user_id: UUID,
            conversation_id: UUID,
    ) -> Conversation:
        ...

    async def create_message(
            self,
            user_id: UUID,
            request: MessageCreate,
    ) -> Message:
        ...

    async def begin_run(
            self,
            *,
            conversation_id: UUID,
            user_id: UUID,
            content: str
    ) -> BeginRunResult:
        ...

    async def finish_run(
            self,
            *,
            execution: BeginRunResult,
            request: FinishRunRequest,
    ) -> None:
        ...