import logging
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import dependencies
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.core.security import verify_password
from app.infrastructure.database.models import User

PASSWORD = "secure-password-2026"


def email() -> str:
    return f"user-{uuid4().hex}@example.com"


def payload(**overrides) -> dict:
    data = {
        "username": "测试用户",
        "email": email(),
        "password": PASSWORD,
    }
    data.update(overrides)
    return data


async def count_user(
    factory: async_sessionmaker[AsyncSession], user_email: str
) -> int:
    async with factory() as session:
        return await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.email == user_email)
        ) or 0


async def get_user(
    factory: async_sessionmaker[AsyncSession], user_email: str
) -> User:
    async with factory() as session:
        return (
            await session.execute(
                select(User).where(User.email == user_email)
            )
        ).scalar_one()


URL = "/api/v1/auth/register"


@pytest.mark.asyncio
async def test_register_success_returns_201_and_creates_user(
    api_client_ctx,
):
    client, _, factory = api_client_ctx
    data = payload()

    response = await client.post(URL, json=data)

    assert response.status_code == 201, response.text
    assert await count_user(factory, data["email"]) == 1


@pytest.mark.asyncio
async def test_register_stores_argon2id_hash_only(api_client_ctx):
    client, _, factory = api_client_ctx
    data = payload()

    response = await client.post(URL, json=data)
    assert response.status_code == 201, response.text

    user = await get_user(factory, data["email"])
    assert user.password_hash != PASSWORD
    assert PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(PASSWORD, user.password_hash) is True


@pytest.mark.asyncio
async def test_register_normalizes_email(api_client_ctx):
    client, _, factory = api_client_ctx
    user_email = email()

    first = await client.post(
        URL, json=payload(email=user_email.upper())
    )
    assert first.status_code == 201, first.text

    second = await client.post(
        URL, json=payload(email=user_email.lower())
    )
    assert second.status_code == 409, second.text
    assert await count_user(factory, user_email.lower()) == 1


@pytest.mark.asyncio
async def test_duplicate_register_returns_409_without_new_user(
    api_client_ctx,
):
    client, _, factory = api_client_ctx
    data = payload()

    first = await client.post(URL, json=data)
    second = await client.post(URL, json=data)

    assert first.status_code == 201, first.text
    assert second.status_code == 409, second.text
    assert await count_user(factory, data["email"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["not-an-email", "a@", "@b.com", ""])
async def test_invalid_email_returns_422(api_client_ctx, invalid):
    client, _, _ = api_client_ctx

    response = await client.post(URL, json=payload(email=invalid))

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_invalid_password_length_returns_422_without_leaking(
    api_client_ctx,
):
    client, _, _ = api_client_ctx
    weak = "123"

    response = await client.post(URL, json=payload(password=weak))

    assert response.status_code == 422, response.text
    assert weak not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("username", ["", "   ", "\t\n"])
async def test_blank_username_rejected(api_client_ctx, username):
    client, _, _ = api_client_ctx

    response = await client.post(URL, json=payload(username=username))

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["id", "password_hash", "role"])
async def test_extra_privileged_field_rejected(api_client_ctx, field):
    client, _, _ = api_client_ctx

    response = await client.post(
        URL, json=payload(**{field: "injected"})
    )

    assert response.status_code == 422, response.text


@pytest.mark.asyncio
async def test_response_never_contains_password(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.post(URL, json=payload())

    assert response.status_code == 201, response.text
    body = response.text.lower()
    assert "password" not in body
    assert PASSWORD.lower() not in body


@pytest.mark.asyncio
async def test_failed_register_leaves_no_user(api_client_ctx):
    client, _, factory = api_client_ctx
    failed_email = email()

    response = await client.post(
        URL,
        json=payload(
            email=failed_email,
            username="   ",
        ),
    )

    assert response.status_code == 422, response.text
    assert await count_user(factory, failed_email) == 0


@pytest.mark.asyncio
async def test_validation_error_response_and_logs_do_not_leak_password(
    api_client_ctx, caplog
):
    secret = "TopSecret-DoNotLeak-123"

    with caplog.at_level(logging.DEBUG):
        response = await client_post(api_client_ctx, password=secret)

    assert response.status_code == 422, response.text
    assert secret not in response.text
    assert secret not in caplog.text


@pytest.mark.asyncio
async def test_conflict_error_response_and_logs_do_not_leak_password(
    api_client_ctx, caplog
):
    client, _, _ = api_client_ctx
    user_email = email()
    first_secret = "FirstSecret-123"
    second_secret = "SecondSecret-DoNotLeak-456"

    with caplog.at_level(logging.DEBUG):
        first = await client.post(
            URL,
            json=payload(email=user_email, password=first_secret),
        )
        second = await client.post(
            URL,
            json=payload(email=user_email, password=second_secret),
        )

    assert first.status_code == 201, first.text
    assert second.status_code == 409, second.text
    assert second_secret not in second.text
    assert second_secret not in caplog.text


async def client_post(api_client_ctx, password: str):
    client, _, _ = api_client_ctx
    return await client.post(
        URL, json=payload(password=password, username="   ")
    )


LOGIN_URL = "/api/v1/auth/login"


@pytest.mark.asyncio
async def test_login_success_returns_200_and_token(api_client_ctx):
    client, _, _ = api_client_ctx
    user_email = email()
    registered = await client.post(
        URL, json=payload(email=user_email)
    )
    assert registered.status_code == 201, registered.text

    response = await client.post(
        LOGIN_URL,
        json={"email": user_email, "password": PASSWORD},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == user_email
    assert body["expires_at"]


@pytest.mark.asyncio
async def test_login_wrong_password_returns_401(api_client_ctx):
    client, _, factory = api_client_ctx
    user_email = email()
    registered = await client.post(
        URL, json=payload(email=user_email)
    )
    assert registered.status_code == 201, registered.text

    response = await client.post(
        LOGIN_URL,
        json={"email": user_email, "password": "definitely-wrong"},
    )

    assert response.status_code == 401, response.text
    assert response.headers["www-authenticate"] == "Bearer"
    assert await count_user(factory, user_email) == 1


@pytest.mark.asyncio
async def test_login_unknown_user_returns_401(api_client_ctx):
    client, _, factory = api_client_ctx
    unknown_email = email()

    response = await client.post(
        LOGIN_URL,
        json={"email": unknown_email, "password": PASSWORD},
    )

    assert response.status_code == 401, response.text
    assert response.headers["www-authenticate"] == "Bearer"
    assert await count_user(factory, unknown_email) == 0


@pytest.mark.asyncio
async def test_invalid_login_password_type_does_not_leak(api_client_ctx):
    client, _, _ = api_client_ctx

    response = await client.post(
        LOGIN_URL,
        json={"email": email(), "password": 12345},
    )

    assert response.status_code == 422, response.text
    assert "12345" not in response.text


@pytest.mark.asyncio
async def test_login_returns_429_when_rate_limited(
    api_client_ctx, monkeypatch
):
    client, _, _ = api_client_ctx
    user_email = email()
    registered = await client.post(URL, json=payload(email=user_email))
    assert registered.status_code == 201, registered.text

    monkeypatch.setattr(
        dependencies,
        "login_rate_limiter",
        FixedWindowRateLimiter(max_requests=1, window_seconds=60),
    )

    first = await client.post(
        LOGIN_URL,
        json={"email": user_email, "password": PASSWORD},
    )
    assert first.status_code == 200, first.text

    second = await client.post(
        LOGIN_URL,
        json={"email": user_email, "password": PASSWORD},
    )
    assert second.status_code == 429, second.text


@pytest.mark.asyncio
async def test_me_returns_current_user(api_client):
    client, user_id = api_client

    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 200, response.text
    assert response.json()["id"] == str(user_id)


@pytest.mark.asyncio
async def test_me_requires_bearer_token(api_client):
    client, _ = api_client
    client.headers.pop("Authorization", None)

    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_logout_revokes_only_current_session_and_is_repeatable(api_client_ctx):
    client, _, _ = api_client_ctx
    user = payload()
    assert (await client.post(URL, json=user)).status_code == 201
    login = {"email": user["email"], "password": user["password"]}
    first, second = [
        (await client.post("/api/v1/auth/login", json=login)).json()["access_token"]
        for _ in range(2)
    ]
    headers = {"Authorization": f"Bearer {first}"}
    for _ in range(2):
        result = await client.post("/api/v1/auth/logout", headers=headers)
        assert result.status_code == 204
        assert not result.content
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second}"})).status_code == 200
