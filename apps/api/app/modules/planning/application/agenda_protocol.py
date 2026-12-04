from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.planning.application.agenda_schemas import AgendaItemResponse


class AgendaQueries(Protocol):
    async def list_agenda(
        self, user_id: UUID, window_start: datetime, window_end: datetime,
    ) -> list[AgendaItemResponse]: ...
