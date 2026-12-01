from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.calendar_event import CalendarEvent

from app.repositories.protocol.calendar_event_protocol import CalendarEventStore


class CalendarEventRepository(CalendarEventStore):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, event: CalendarEvent) -> None:
        self.session.add(event)

    async def get_active(self, event_id: UUID, user_id: UUID) -> CalendarEvent | None:
        statement = select(CalendarEvent).where(
            CalendarEvent.id == event_id,
            CalendarEvent.user_id == user_id,
            CalendarEvent.is_deleted.is_(False),
        )
        return await self.session.scalar(statement)
