from uuid import UUID
from sqlalchemy import func, select, exists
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
            .order_by(Message.sequence)
        )

        messages = await self.session.execute(operation)

        return list(messages.scalars())

    async def has_pending_run(
            self,
            conversation_id: UUID,
    ) -> bool:
        operation = select(
            exists().where(
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
                Message.run_status == "pending",
            )
        )

        is_pending = await self.session.scalar(operation)

        return bool(is_pending)


    async def get_max_sequence(
            self,
            conversation_id: UUID,
    ) -> int:

        operation = (
            select(func.max(Message.sequence))
            .where(Message.conversation_id == conversation_id)
        )

        max_sequence = await self.session.scalar(operation)

        if not max_sequence:
            return 0

        return max_sequence


    async def next_sequence(self, conversation_id: UUID) -> int:
        return await self.get_max_sequence(conversation_id) + 1