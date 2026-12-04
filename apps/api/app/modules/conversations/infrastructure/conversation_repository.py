from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.conversation import Conversation

class ConversationRepository:

    def __init__(self, session: AsyncSession):
        self.session = session


    def add(self, conversation:Conversation) -> Conversation:
        self.session.add(conversation)
        return conversation


    async def get_by_id(
            self,
            conversation_id:UUID,
            user_id:UUID
    ) -> Conversation | None:

        operation = (
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id
            ).limit(1)
        )

        return await self.session.scalar(operation)


    async def get_by_id_for_update(
            self,
            user_id:UUID,
            conversation_id:UUID
    ) -> Conversation | None:

        row_lock_operation = (
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id
            )
            .limit(1)
            .with_for_update()
        )

        return await self.session.scalar(row_lock_operation)


    async def list_by_user_id(
            self,
            user_id:UUID
    ) -> list[Conversation]:

        operation = (
            select(Conversation)
            .where(
                Conversation.user_id == user_id
            )
            .order_by(
                Conversation.updated_at.desc(),
                Conversation.created_at.desc()
            )
        )

        conversations = await self.session.execute(operation)
        return list(conversations.scalars())


    async def update_title(
            self,
            title:str
    ) -> None:
        operation = (
            update(Conversation.title)
            .values(title=title)
        )

        await self.session.execute(operation)
