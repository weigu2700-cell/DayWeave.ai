from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.models.user_session import UserSession


class UserSessionStore(Protocol):
    def add(self, user_session: UserSession) -> None: ...

    async def get_active_user_id(self, token_hash: str, now: datetime) -> UUID | None: ...

    async def revoke(self, token_hash: str, now: datetime) -> None: ...
