from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.schemas.agenda import AgendaItemResponse


class AgendaQueries(Protocol):
    async def list_agenda(
        self, user_id: UUID, window_start: datetime, window_end: datetime,
    ) -> list[AgendaItemResponse]: ...
