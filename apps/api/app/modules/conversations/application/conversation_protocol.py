from typing import Protocol
from uuid import UUID

from app.modules.conversations.model.conversation import Conversation
from app.modules.conversations.schema.conversation_schema import (
    ConversationCreate, ConversationUpdate, ConversationList, ConversationRead
)


class ConversationProtocol(Protocol):

    async def create_conversation(
            self,
            request: ConversationCreate
    ) -> Conversation:
        ...

    async def update_conversation(
            self,
            request: ConversationUpdate
    ) -> Conversation:
        ...

    async def list_conversations(
            self,
            user_id: UUID
    ) -> list[Conversation]:
        ...

    async def get_conversation(
            self,
            conversation_id: UUID,
            user_id: UUID
    ) -> Conversation:
        ...
