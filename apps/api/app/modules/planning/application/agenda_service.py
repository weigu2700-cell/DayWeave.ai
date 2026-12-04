from datetime import datetime
from uuid import UUID

from app.modules.planning.infrastructure.agenda_repository import AgendaRepository
from app.modules.planning.application.agenda_schemas import AgendaItemResponse
from app.modules.planning.application.agenda_protocol import AgendaQueries


class AgendaService(AgendaQueries):
    def __init__(self, repository: AgendaRepository) -> None:
        self.repository = repository

    async def list_agenda(
        self,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
    ) -> list[AgendaItemResponse]:
        task_blocks = await self.repository.list_task_blocks(
            user_id, window_start, window_end
        )
        calendar_events = await self.repository.list_calendar_events(
            user_id, window_start, window_end
        )

        items = [
            AgendaItemResponse(
                id=block.id,
                type="task_block",
                title=title,
                start_time=block.start_at,
                end_time=block.end_at,
                task_id=task_id,
                task_status=task_status,
            )
            for block, title, task_id, task_status in task_blocks
        ]
        items.extend(
            AgendaItemResponse(
                id=event.id,
                type="calendar_event",
                title=event.title,
                start_time=event.start_at,
                end_time=event.end_at,
                task_id=None,
                task_status=None,
            )
            for event in calendar_events
        )

        return sorted(
            items,
            key=lambda item: (item.start_time, item.type, item.id),
        )

