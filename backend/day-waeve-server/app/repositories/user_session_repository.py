from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.user_session import UserSession

from app.repositories.protocol.user_session_protocol import UserSessionStore


class UserSessionRepository(UserSessionStore):
    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, user_session: UserSession) -> None:
        self.session.add(user_session)

    async def get_active_user_id(self, token_hash: str, now: datetime) -> UUID | None:
        stmt = (
            select(UserSession.user_id)
            .where(
                UserSession.token_hash == token_hash,
                UserSession.expires_at > now,
                UserSession.revoked_at.is_(None),
            )
        )

        return await self.session.scalar(stmt)

    async def revoke(self, token_hash: str, now: datetime) -> None:
        await self.session.execute(
            update(UserSession)
            .where(UserSession.token_hash == token_hash, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
