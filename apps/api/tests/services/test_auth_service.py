import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bootstrap.composition import build_auth_service
from app.core.exceptions import EmailAlreadyExistsError
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.core.security import verify_password
from app.infrastructure.database.models import User
from app.modules.identity.application.user_schemas import RegisterRequest


def make_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(
        max_requests=10_000, window_seconds=60
    )


def register_data(**overrides) -> RegisterRequest:
    payload = {
        "username": "测试用户",
        "email": "user@example.com",
        "password": "secure-password",
    }
    payload.update(overrides)
    return RegisterRequest.model_validate(payload)


@pytest.mark.asyncio
async def test_register_success(session_factory):
    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).register(
            register_data(username="  小明  ", email="USER@Example.COM")
        )

    assert result.username == "小明"
    assert result.email == "user@example.com"


@pytest.mark.asyncio
async def test_register_stores_hashed_password(session_factory):
    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).register(register_data())

    async with session_factory() as session:
        user = (
            await session.execute(
                select(User).where(User.id == result.id)
            )
        ).scalar_one()

    assert user.password_hash != "secure-password"
    assert "secure-password" not in user.password_hash
    assert verify_password("secure-password", user.password_hash) is True
    assert user.timezone == "UTC"


@pytest.mark.asyncio
async def test_register_rejects_duplicate_email(session_factory):
    async with session_factory() as session:
        await build_auth_service(session, make_limiter()).register(register_data())

    async with session_factory() as session:
        with pytest.raises(EmailAlreadyExistsError, match="邮箱"):
            await build_auth_service(session, make_limiter()).register(
                register_data(username="另一个用户")
            )


@pytest.mark.asyncio
async def test_register_duplicate_email_is_case_insensitive(
    session_factory,
):
    async with session_factory() as session:
        await build_auth_service(session, make_limiter()).register(register_data())

    async with session_factory() as session:
        with pytest.raises(EmailAlreadyExistsError):
            await build_auth_service(session, make_limiter()).register(
                register_data(
                    username="另一个用户",
                    email="USER@EXAMPLE.COM",
                )
            )
