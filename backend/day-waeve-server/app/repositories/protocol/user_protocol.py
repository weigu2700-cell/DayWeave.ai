from typing import Protocol
from uuid import UUID

from app.domain.models.user import User


class UserLock(Protocol):
    async def get_user_by_id_for_update(self, user_id: UUID) -> User | None: ...


class UserStore(UserLock, Protocol):
    def add(self, user: User) -> None: ...

    async def get_user_by_id(self, user_id: UUID) -> User | None: ...

    async def get_user_by_email(self, email: str) -> User | None: ...
