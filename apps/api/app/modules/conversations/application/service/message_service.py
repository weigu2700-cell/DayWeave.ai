from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConversationNotFoundError
from app.modules.conversations.application.message_protocol import MessageProtocol
from app.modules.conversations.infrastructure.conversation_repository import ConversationRepository
from app.modules.conversations.infrastructure.message_repository import MessageRepository
from app.modules.conversations.model.message import Message


class MessageService(MessageProtocol):
    def __init__(self, session: AsyncSession) -> None:
        self.repository = MessageRepository(session)
        self.conversation_repository = ConversationRepository(session)

    async def list_messages(
            self,
            conversation_id: UUID,
            user_id: UUID,
    ) -> list[Message]:

        conversation = await self.conversation_repository.get_by_id(
            conversation_id,
            user_id,
        )

        if conversation is None:
            raise ConversationNotFoundError("对话不存在")

        return await self.repository.list_by_conversation_id(conversation_id)
