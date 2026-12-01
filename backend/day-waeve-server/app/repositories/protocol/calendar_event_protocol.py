from typing import Protocol
from uuid import UUID

from app.domain.models.calendar_event import CalendarEvent


class CalendarEventStore(Protocol):
    def add(self, event: CalendarEvent) -> None: ...

    async def get_active(self, event_id: UUID, user_id: UUID) -> CalendarEvent | None: ...
