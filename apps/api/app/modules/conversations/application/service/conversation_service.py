from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.conversation import Conversation
from app.modules.conversations.schema.conversation_schema import (
    ConversationCreate,
    ConversationUpdate
)
from app.modules.conversations.infrastructure.conversation_repository import ConversationRepository
from app.modules.conversations.application.conversation_protocol import ConversationProtocol

class ConversationService(ConversationProtocol):

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ConversationRepository(session)


    async def create_conversation(
            self,
            request: ConversationCreate,
    ) -> Conversation:

        conversation = Conversation(
            user_id=request.user_id,
            title=request.title,
        )

        self.repository.add(conversation)
        await self.session.flush()

        return conversation


    async def update_conversation(
            self,
            request: ConversationUpdate,
    ) -> Conversation:

        async with self.session.begin():
            for_update_lock = await self.repository.get_by_id_for_update(
                request.id,
                request.user_id,
            )

            if for_update_lock is None:
                raise ValueError("对话未找到")

            await self.repository.update_title(request.title)
            await self.session.flush()

            return Conversation(
                id=request.id,
                user_id=request.user_id,
                title=request.title
            )


    async def list_conversations(
            self,
            user_id: UUID
    ) -> list[Conversation]:

        conversation_list = await self.repository.list_by_user_id(
            user_id,
        )

        return conversation_list


    async def get_conversation(
            self,
            conversation_id: UUID,
            user_id: UUID
    ) -> Conversation:

        conversation = await self.repository.get_by_id(
            conversation_id,
            user_id,
        )

        if conversation is None:
            raise ValueError("未找到对话")

        return conversation