from uuid import UUID

from app.modules.conversations.model.message import Message
from app.modules.conversations.schema.message_schema import MessageCreate
from typing import Protocol


class MessageProtocol(Protocol):

    async def create_message(
            self,
            request: MessageCreate
    ) -> Message:
        ...

    async def list_messages(
            self,
            conversation_id: UUID
    ) -> list[Message]:
        ...

