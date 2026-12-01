from datetime import datetime
from typing import Protocol
from uuid import UUID


class OccupancyReader(Protocol):
    async def get_occupied_intervals(
        self,
        user_id: UUID,
        window_start: datetime,
        window_end: datetime,
        *,
        exclude_event_id: UUID | None = None,
        exclude_block_id: UUID | None = None,
    ) -> list[tuple[datetime, datetime]]: ...
