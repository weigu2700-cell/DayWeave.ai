from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.message import Message

class MessageRepository:

    def __init__(self,session: AsyncSession) -> None:
        self.session = session

    def add(self, message: Message) -> Message:
        self.session.add(message)
        return message

    async def list_by_conversation_id(self, conversation_id: UUID) -> list[Message]:
        operation = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )

        messages = await self.session.execute(operation)

        return list(messages.scalars())
