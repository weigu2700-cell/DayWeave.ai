from uuid import UUID
from app.modules.conversations.model.message import Message
from app.modules.conversations.schema.message_schema import MessageCreate
from app.modules.conversations.infrastructure.message_repository import MessageRepository
from sqlalchemy.ext.asyncio import AsyncSession


class MessageService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = MessageRepository(session)


    async def create_message(
            self,
            request: MessageCreate
    ) -> Message:

        message = Message(
            role=request.role,
            conversation_id=request.conversation_id,
            content=request.content
        )

        self.repository.add(message)
        await self.session.flush()

        return message


    async def list_messages(
            self,
            conversation_id: UUID
    ) -> list[Message]:

        return await self.repository.list_by_conversation_id(conversation_id)