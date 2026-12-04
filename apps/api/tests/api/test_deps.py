from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import update

from app.bootstrap.composition import build_auth_service
from app.api.dependencies import get_current_user_id
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.core.security import hash_session_token
from app.infrastructure.database.models import User, UserSession
from app.modules.identity.application.auth_schemas import LoginRequest
from app.modules.identity.application.user_schemas import RegisterRequest

PASSWORD = "deps-test-password"


def credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def make_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(
        max_requests=10_000, window_seconds=60
    )


async def create_login(session_factory):
    email = f"deps-{uuid4().hex}@example.com"
    async with session_factory() as session:
        await build_auth_service(session, make_limiter()).register(
            RegisterRequest.model_validate(
                {
                    "username": "依赖测试用户",
                    "email": email,
                    "password": PASSWORD,
                }
            )
        )

    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).login(
            LoginRequest.model_validate(
                {"email": email, "password": PASSWORD}
            )
        )

    return result.user.id, result.access_token


@pytest.mark.asyncio
async def test_valid_token_returns_user_id(session_factory):
    user_id, token = await create_login(session_factory)

    async with session_factory() as session:
        resolved = await get_current_user_id(
            auth=build_auth_service(session, make_limiter()),
            credentials=credentials(token),
        )

    assert resolved == user_id


@pytest.mark.asyncio
async def test_missing_credentials_raises_401(session_factory):
    async with session_factory() as session:
        with pytest.raises(HTTPException) as caught:
            await get_current_user_id(
                auth=build_auth_service(session, make_limiter()), credentials=None
            )

    assert caught.value.status_code == 401
    assert caught.value.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_unknown_token_raises_401(session_factory):
    async with session_factory() as session:
        with pytest.raises(HTTPException) as caught:
            await get_current_user_id(
                auth=build_auth_service(session, make_limiter()),
                credentials=credentials("not-a-valid-token"),
            )

    assert caught.value.status_code == 401
    assert caught.value.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_expired_session_raises_401(session_factory):
    user_id, token = await create_login(session_factory)
    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        async with session.begin():
            await session.execute(
                update(UserSession)
                .where(
                    UserSession.user_id == user_id,
                    UserSession.token_hash
                    == hash_session_token(token),
                )
                .values(
                    created_at=now - timedelta(hours=2),
                    expires_at=now - timedelta(hours=1),
                )
            )

    async with session_factory() as session:
        with pytest.raises(HTTPException) as caught:
            await get_current_user_id(
                auth=build_auth_service(session, make_limiter()), credentials=credentials(token)
            )

    assert caught.value.status_code == 401


@pytest.mark.asyncio
async def test_revoked_session_raises_401(session_factory):
    user_id, token = await create_login(session_factory)

    async with session_factory() as session:
        async with session.begin():
            await session.execute(
                update(UserSession)
                .where(
                    UserSession.user_id == user_id,
                    UserSession.token_hash
                    == hash_session_token(token),
                )
                .values(revoked_at=datetime.now(timezone.utc))
            )

    async with session_factory() as session:
        with pytest.raises(HTTPException) as caught:
            await get_current_user_id(
                auth=build_auth_service(session, make_limiter()), credentials=credentials(token)
            )

    assert caught.value.status_code == 401


@pytest.mark.asyncio
async def test_token_with_bearer_substring_is_accepted(session_factory):
    """只要格式合法且会话有效，token 内容不影响鉴权。"""
    user_id = uuid4()
    token = "Bearer" + "A" * 37
    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        async with session.begin():
            session.add(
                User(
                    id=user_id,
                    display_name="依赖测试用户",
                    email=f"deps-{uuid4().hex}@example.com",
                    password_hash="test-only",
                    timezone="UTC",
                )
            )
            session.add(
                UserSession(
                    user_id=user_id,
                    token_hash=hash_session_token(token),
                    created_at=now - timedelta(seconds=1),
                    expires_at=now + timedelta(hours=1),
                )
            )

    async with session_factory() as session:
        resolved = await get_current_user_id(
            auth=build_auth_service(session, make_limiter()),
            credentials=credentials(token),
        )

    assert resolved == user_id


@pytest.mark.asyncio
async def test_protected_endpoint_requires_bearer(api_client_ctx):
    from app.main import app

    client, _, _ = api_client_ctx
    client.headers.pop("Authorization", None)

    response = await client.get("/api/v1/tasks")

    assert response.status_code == 401, response.text
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_non_bearer_scheme_returns_401(api_client_ctx):
    from app.main import app

    client, _, _ = api_client_ctx
    app.dependency_overrides.pop(get_current_user_id, None)

    response = await client.get(
        "/api/v1/tasks",
        headers={"Authorization": "Basic abc"},
    )

    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_valid_token_works_on_protected_endpoint(api_client_ctx):
    from app.main import app

    client, _, _ = api_client_ctx
    app.dependency_overrides.pop(get_current_user_id, None)

    user_email = f"deps-{uuid4().hex}@example.com"
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "依赖测试用户",
            "email": user_email,
            "password": PASSWORD,
        },
    )
    assert registered.status_code == 201, registered.text

    logged_in = await client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": PASSWORD},
    )
    assert logged_in.status_code == 200, logged_in.text
    token = logged_in.json()["access_token"]

    response = await client.get(
        "/api/v1/tasks",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
