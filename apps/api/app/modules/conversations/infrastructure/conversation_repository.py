from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.conversation import Conversation

class ConversationRepository:

    def __init__(self, session: AsyncSession):
        self.session = session


    def add(self, conversation: Conversation) -> Conversation:
        self.session.add(conversation)
        return conversation

