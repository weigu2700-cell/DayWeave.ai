from uuid import UUID

from app.modules.conversations.model.message import Message
from typing import Protocol


class MessageProtocol(Protocol):
    async def list_messages(
            self,
            conversation_id: UUID,
            user_id: UUID,
    ) -> list[Message]:
        ...
