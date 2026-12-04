from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.database.models import User, UserSession


def future(hours: int = 1) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)


async def create_user(
    factory: async_sessionmaker[AsyncSession], user_id: UUID
) -> None:
    async with factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="会话测试用户",
                    email=f"session-{user_id.hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )


def test_table_structure():
    table = UserSession.__table__

    assert table.name == "user_sessions"
    assert set(table.columns.keys()) == {
        "id",
        "user_id",
        "token_hash",
        "created_at",
        "expires_at",
        "revoked_at",
    }

    foreign_keys = list(table.foreign_keys)
    assert len(foreign_keys) == 1
    assert foreign_keys[0].target_fullname == "users.id"
    assert foreign_keys[0].ondelete == "CASCADE"

    constraint_names = {c.name for c in table.constraints}
    assert "ck_user_session_expires_after_created" in constraint_names
    assert "uq_user_session_token_hash" in constraint_names

    index_names = {i.name for i in table.indexes}
    assert "idx_user_session_user_expires" in index_names


@pytest.mark.asyncio
async def test_insert_session_with_defaults(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                UserSession(
                    user_id=user_id,
                    token_hash="a" * 64,
                    expires_at=future(),
                )
            )

    async with session_factory() as session:
        row = (
            await session.execute(
                select(UserSession).where(
                    UserSession.token_hash == "a" * 64
                )
            )
        ).scalar_one()

    assert isinstance(row.id, UUID)
    assert row.created_at.tzinfo is not None
    assert row.expires_at > row.created_at
    assert row.revoked_at is None


@pytest.mark.asyncio
async def test_unique_token_hash(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)
    token = "b" * 64

    async with session_factory() as session:
        async with session.begin():
            session.add(
                UserSession(
                    user_id=user_id,
                    token_hash=token,
                    expires_at=future(),
                )
            )

    with pytest.raises(IntegrityError):
        async with session_factory() as session:
            async with session.begin():
                session.add(
                    UserSession(
                        user_id=user_id,
                        token_hash=token,
                        expires_at=future(2),
                    )
                )


@pytest.mark.asyncio
async def test_expires_at_must_be_after_created_at(session_factory):
    user_id = uuid4()
    await create_user(session_factory, user_id)

    with pytest.raises(IntegrityError):
        async with session_factory() as session:
            async with session.begin():
                session.add(
                    UserSession(
                        user_id=user_id,
                        token_hash="c" * 64,
                        expires_at=datetime.now(timezone.utc)
                        - timedelta(hours=1),
                    )
                )


@pytest.mark.asyncio
async def test_user_id_foreign_key_enforced(session_factory):
    with pytest.raises(IntegrityError):
        async with session_factory() as session:
            async with session.begin():
                session.add(
                    UserSession(
                        user_id=uuid4(),
                        token_hash="d" * 64,
                        expires_at=future(),
                    )
                )


@pytest.mark.asyncio
async def test_index_exists_in_database(session_factory):
    async with session_factory() as session:
        indexes = await session.run_sync(
            lambda sync_session: inspect(sync_session.bind).get_indexes(
                "user_sessions"
            )
        )

    assert any(
        index["name"] == "idx_user_session_user_expires"
        for index in indexes
    )
