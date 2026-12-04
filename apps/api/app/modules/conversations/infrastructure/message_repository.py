from typing import Literal
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from uuid import UUID
from sqlalchemy import func, select, exists, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversations.model.message import Message


class MessageRepository:

    def __init__(self, session: AsyncSession) -> None:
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

    async def finish_pending_message(
            self,
            *,
            conversation_id: UUID,
            assistant_message_id: UUID,
            run_id: UUID,
            content: str | None,
            run_status: AgentRunStatus,
            stop_reason: AgentStopReason,
            business_state: Literal[
                "not_attempted", "reported", "unknown"
            ],
            business_result: dict[str, object] | None,
    ) -> UUID | None:
        operation = (
            update(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.id == assistant_message_id,
                Message.run_id == run_id,
                Message.role == "assistant",
                Message.run_status == "pending",
            )
            .values(
                run_status=run_status,
                stop_reason=stop_reason,
                business_state=business_state,
                business_result=business_result,
                content=content,
            )
            .returning(Message.id)
        )

        return await self.session.scalar(operation)

    async def list_recent_messages(
            self,
            *,
            conversation_id: UUID,
            before_sequence: int,
            limit: int,
    ) -> list[Message]:
        operation = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.sequence < before_sequence,
            )
            .order_by(Message.sequence.desc())
            .limit(limit)
        )

        result = await self.session.execute(operation)
        messages = list(result.scalars())
        messages.reverse()
        return messages
