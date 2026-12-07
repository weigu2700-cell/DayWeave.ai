from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.core.exceptions import (
    ConversationNotFoundError,
    ConversationBusyError,
    ConversationRunStateError,
)
import uuid
from datetime import datetime, timezone

from app.modules.conversations.application.models import BeginRunResult, FinishRunRequest
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.conversation import Conversation
from app.modules.conversations.model.message import Message
from app.modules.conversations.schema.conversation_schema import (
    ConversationCreate,
    ConversationUpdate,
)
from app.modules.conversations.infrastructure.conversation_repository import ConversationRepository
from app.modules.conversations.infrastructure.message_repository import MessageRepository
from app.modules.conversations.application.conversation_protocol import ConversationProtocol


class ConversationService(ConversationProtocol):

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ConversationRepository(session)
        self.message_repository = MessageRepository(session)

    async def create_conversation(
            self,
            user_id: UUID,
            request: ConversationCreate,
    ) -> Conversation:

        conversation = Conversation(
            user_id=user_id,
            title=request.title,
        )

        async with self.session.begin():
            self.repository.add(conversation)
            await self.session.flush()

        return conversation

    async def update_conversation(
            self,
            user_id: UUID,
            request: ConversationUpdate,
    ) -> Conversation:

        async with self.session.begin():
            conversation = await self.repository.get_by_id_for_update(
                request.id,
                user_id,
            )

            if conversation is None:
                raise ValueError("对话未找到")

            conversation.title = request.title
            await self.session.flush()

        return conversation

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
            user_id: UUID,
            conversation_id: UUID,
    ) -> Conversation:

        conversation = await self.repository.get_by_id(
            conversation_id,
            user_id,
        )

        if conversation is None:
            raise ValueError("未找到对话")

        return conversation


    async def begin_run(
            self,
            *,
            conversation_id: UUID,
            user_id: UUID,
            content: str
    ) -> BeginRunResult:

        async with self.session.begin():
            conversation = await self.repository.get_by_id_for_update(
                conversation_id,
                user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(
                    404,
                    "对话不存在"
                )

            has_pending_run = await self.message_repository.has_pending_run(
                conversation.id,
            )

            if has_pending_run:
                raise ConversationBusyError(
                    409,
                    "有正在响应的消息"
                )

            sequence = await self.message_repository.next_sequence(
                conversation_id,
            )

            run_id = uuid.uuid4()

            user_message = Message(
                conversation_id=conversation_id,
                sequence=sequence,
                role="user",
                content=content,
                run_id=run_id,
            )

            self.message_repository.add(user_message)

            assistant_message = Message(
                conversation_id=conversation_id,
                sequence=sequence + 1,
                role="assistant",
                content=None,
                run_id=run_id,
                run_status="pending",
            )

            self.message_repository.add(assistant_message)
            conversation.updated_at = datetime.now(timezone.utc)

            await self.session.flush()

            return BeginRunResult(
                conversation_id=conversation_id,
                user_id=user_id,
                run_id=run_id,
                user_message_id=user_message.id,
                assistant_message_id=assistant_message.id,
                user_message_sequence=user_message.sequence,
            )

    async def finish_run(
            self,
            *,
            execution: BeginRunResult,
            request: FinishRunRequest,
    ) -> None:

        async with self.session.begin():
            conversation = await self.repository.get_by_id_for_update(
                execution.conversation_id,
                execution.user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(
                    404,
                    "未找到对话"
                )

            result = await self.message_repository.finish_pending_message(
                conversation_id=conversation.id,
                assistant_message_id=execution.assistant_message_id,
                run_id=execution.run_id,
                content=request.content,
                run_status=AgentRunStatus(request.run_status),
                stop_reason=AgentStopReason(request.stop_reason),
                business_state=request.business_state,
                business_result=request.business_result,
            )

            if result is None:
                raise ConversationRunStateError("待处理的助手消息不存在或状态已变更")

            conversation.updated_at = datetime.now(timezone.utc)

            await self.session.flush()

    async def load_run_history(
            self,
            *,
            execution: BeginRunResult,
            limit: int,
    ) -> list[Message]:

        if limit <= 0:
            raise ValueError("limit 必须大于 0")

        async with self.session.begin():
            conversation = await self.repository.get_by_id(
                execution.conversation_id,
                execution.user_id,
            )

            if conversation is None:
                raise ConversationNotFoundError(
                    "未找到对应对话"
                )

            messages = await self.message_repository.list_recent_messages(
                conversation_id=execution.conversation_id,
                before_sequence=execution.user_message_sequence,
                limit=limit
            )

            return messages



