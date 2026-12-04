import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

import app.modules.identity.application.service.auth_service as auth_service_module
from app.bootstrap.composition import build_auth_service
from app.core.config import settings
from app.core.exceptions import (
    InvalidCredentialsError,
    RateLimitExceededError,
)
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_session_token,
)
from app.infrastructure.database.models import User, UserSession
from app.modules.identity.schema.auth_schemas import LoginRequest
from app.modules.identity.schema.user_schemas import RegisterRequest

PASSWORD = "correct-password"


def make_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(
        max_requests=10_000, window_seconds=60
    )


async def create_user(
    factory: async_sessionmaker[AsyncSession], email: str
) -> None:
    async with factory() as session:
        await build_auth_service(session, make_limiter()).register(
            RegisterRequest.model_validate(
                {
                    "username": "登录测试用户",
                    "email": email,
                    "password": PASSWORD,
                }
            )
        )


def login_data(email: str, password: str) -> LoginRequest:
    return LoginRequest.model_validate(
        {"email": email, "password": password}
    )


@pytest.mark.asyncio
async def test_login_returns_token_and_user(session_factory):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).login(
            login_data(email, PASSWORD)
        )

    assert result.token_type == "bearer"
    assert result.access_token
    assert result.user.email == email
    assert result.expires_at.tzinfo is not None


@pytest.mark.asyncio
async def test_login_stores_only_token_hash(session_factory):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).login(
            login_data(email, PASSWORD)
        )

    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(UserSession).where(
                    UserSession.user_id == result.user.id
                )
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].token_hash == hash_session_token(
            result.access_token
        )
        assert rows[0].token_hash != result.access_token
        count = await session.scalar(
            select(func.count())
            .select_from(UserSession)
            .where(UserSession.user_id == result.user.id)
        )
        assert count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "email,password",
    [
        ("wrong@example.com", PASSWORD),  # 用户不存在
    ],
)
async def test_login_unknown_email_rejected(
    session_factory, email, password
):
    async with session_factory() as session:
        with pytest.raises(InvalidCredentialsError):
            await build_auth_service(session, make_limiter()).login(
                login_data(email, password)
            )


@pytest.mark.asyncio
async def test_login_wrong_password_rejected(session_factory):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    async with session_factory() as session:
        with pytest.raises(InvalidCredentialsError):
            await build_auth_service(session, make_limiter()).login(
                login_data(email, "wrong-password")
            )

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(UserSession)
        )
        assert count == 0


@pytest.mark.asyncio
async def test_repeated_login_creates_independent_sessions(session_factory):
    """每次成功登录都签发全新 token，并写入一条独立的 Session。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    tokens: list[str] = []
    user_id = None
    for _ in range(3):
        async with session_factory() as session:
            result = await build_auth_service(session, make_limiter()).login(
                login_data(email, PASSWORD)
            )
        tokens.append(result.access_token)
        user_id = result.user.id

    assert len(set(tokens)) == 3

    async with session_factory() as session:
        rows = (
            await session.scalars(
                select(UserSession).where(
                    UserSession.user_id == user_id
                )
            )
        ).all()

    assert len(rows) == 3
    assert len({row.id for row in rows}) == 3
    assert {row.token_hash for row in rows} == {
        hash_session_token(token) for token in tokens
    }


@pytest.mark.asyncio
async def test_session_timestamps_match_token_ttl(session_factory):
    """Session 的创建/过期时间与登录时刻及配置的 TTL 一致。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    before = datetime.now(timezone.utc)
    async with session_factory() as session:
        result = await build_auth_service(session, make_limiter()).login(
            login_data(email, PASSWORD)
        )
    after = datetime.now(timezone.utc)

    async with session_factory() as session:
        row = (
            await session.scalars(
                select(UserSession).where(
                    UserSession.user_id == result.user.id
                )
            )
        ).one()

    assert before <= row.created_at <= after
    assert row.expires_at - row.created_at == timedelta(
        seconds=settings.session_ttl_seconds
    )
    assert result.expires_at == row.expires_at


@pytest.mark.asyncio
async def test_password_verification_has_no_active_transaction(
    session_factory, monkeypatch
):
    """密码校验在事务外执行：校验时不持有任何数据库事务。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    observed: list[bool] = []
    real_verify = auth_service_module.verify_password_async

    async def spy_verify(password, hashed_password):
        observed.append(session.in_transaction())
        return await real_verify(password, hashed_password)

    async with session_factory() as session:
        monkeypatch.setattr(
            auth_service_module,
            "verify_password_async",
            spy_verify,
        )
        await build_auth_service(session, make_limiter()).login(login_data(email, PASSWORD))

    assert observed == [False]


def make_login_engine():
    url = make_url(settings.database_url)
    if url.database != "dayweave_test":
        raise RuntimeError("并发登录测试必须使用 dayweave_test 数据库")
    return create_async_engine(url, isolation_level="READ COMMITTED")


@pytest.mark.asyncio
async def test_password_change_during_login_rejects_old_credentials():
    """校验通过后密码被并发修改，旧凭证不得再签发新 Session。"""
    engine = make_login_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    email = f"race-login-{uuid4().hex}@example.com"
    tasks: list[asyncio.Task] = []

    reached_second_tx = asyncio.Event()
    proceed = asyncio.Event()

    try:
        async with factory() as session:
            created = await build_auth_service(session, make_limiter()).register(
                RegisterRequest.model_validate(
                    {
                        "username": "并发登录用户",
                        "email": email,
                        "password": PASSWORD,
                    }
                )
            )
        user_id = created.id

        async with factory() as session:
            service = build_auth_service(session, make_limiter())
            original_for_update = (
                service.user_repository.get_user_by_id_for_update
            )

            async def paused_for_update(uid):
                reached_second_tx.set()
                await proceed.wait()
                return await original_for_update(uid)

            service.user_repository.get_user_by_id_for_update = (
                paused_for_update
            )

            task = asyncio.create_task(
                service.login(login_data(email, PASSWORD))
            )
            tasks.append(task)
            await asyncio.wait_for(reached_second_tx.wait(), timeout=5)

            # 另一个请求提交新密码
            async with factory() as other_session:
                async with other_session.begin():
                    result = await other_session.execute(
                        update(User)
                        .where(User.id == user_id)
                        .values(
                            password_hash=hash_password("new-password-123")
                        )
                    )
                    assert result.rowcount == 1

            proceed.set()
            with pytest.raises(InvalidCredentialsError):
                await asyncio.wait_for(task, timeout=10)

        async with factory() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(UserSession)
                .where(UserSession.user_id == user_id)
            )
            assert count == 0
    finally:
        proceed.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        async with factory() as session:
            async with session.begin():
                await session.execute(
                    delete(User).where(User.email == email)
                )
        await engine.dispose()


@pytest.mark.asyncio
async def test_session_write_failure_rolls_back(
    session_factory, monkeypatch
):
    """写入 Session 失败时事务必须回滚，不留下任何会话记录。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    async with session_factory() as session:
        service = build_auth_service(session, make_limiter())
        repository = service.user_session_repository
        original_add = repository.add

        def failing_add(user_session):
            original_add(user_session)
            raise RuntimeError("simulated write failure")

        monkeypatch.setattr(repository, "add", failing_add)

        with pytest.raises(RuntimeError, match="simulated write failure"):
            await service.login(login_data(email, PASSWORD))

        assert not session.in_transaction()

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(UserSession)
        )
        assert count == 0


@pytest.mark.asyncio
async def test_unknown_hash_logs_redacted_runs_dummy_and_rejects(
    session_factory, monkeypatch, caplog
):
    """无法识别的哈希：脱敏安全日志 + 一次 Dummy Hash 校验 + 拒绝登录。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    corrupted_hash = "not-a-recognized-hash"
    async with session_factory() as session:
        async with session.begin():
            await session.execute(
                update(User)
                .where(User.email == email)
                .values(password_hash=corrupted_hash)
            )

    calls: list[tuple[str, str]] = []
    real_verify = auth_service_module.verify_password_async

    async def spy(plain, hashed):
        calls.append((plain, hashed))
        return await real_verify(plain, hashed)

    monkeypatch.setattr(auth_service_module, "verify_password_async", spy)

    with caplog.at_level(
        logging.WARNING, logger="app.modules.identity.application.service.auth_service"
    ):
        async with session_factory() as session:
            with pytest.raises(InvalidCredentialsError):
                await build_auth_service(session, make_limiter()).login(
                    login_data(email, PASSWORD)
                )

    assert len(calls) == 2
    assert calls[0] == (PASSWORD, corrupted_hash)
    assert calls[1] == (PASSWORD, DUMMY_PASSWORD_HASH)

    assert "login.unknown_password_hash" in caplog.text
    assert PASSWORD not in caplog.text
    assert email not in caplog.text
    assert corrupted_hash not in caplog.text

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(UserSession)
        )
        assert count == 0


@pytest.mark.asyncio
async def test_normal_verification_failure_does_not_run_dummy(
    session_factory, monkeypatch
):
    """正常密码错误只校验一次，不进入 Dummy Hash 分支。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    calls: list[tuple[str, str]] = []
    real_verify = auth_service_module.verify_password_async

    async def spy(plain, hashed):
        calls.append((plain, hashed))
        return await real_verify(plain, hashed)

    monkeypatch.setattr(auth_service_module, "verify_password_async", spy)

    async with session_factory() as session:
        with pytest.raises(InvalidCredentialsError):
            await build_auth_service(session, make_limiter()).login(
                login_data(email, "wrong-password")
            )

    assert len(calls) == 1
    assert calls[0][1] != DUMMY_PASSWORD_HASH


@pytest.mark.asyncio
async def test_unexpected_verification_error_propagates(
    session_factory, monkeypatch, caplog
):
    """非 UnknownHashError 的系统异常必须向上传递，不伪装成登录失败。"""
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)

    async def boom(plain, hashed):
        raise RuntimeError("verification backend unavailable")

    monkeypatch.setattr(auth_service_module, "verify_password_async", boom)

    with caplog.at_level(
        logging.WARNING, logger="app.modules.identity.application.service.auth_service"
    ):
        async with session_factory() as session:
            with pytest.raises(RuntimeError, match="verification backend"):
                await build_auth_service(session, make_limiter()).login(
                    login_data(email, PASSWORD)
                )

    assert "login.unknown_password_hash" not in caplog.text

    async with session_factory() as session:
        count = await session.scalar(
            select(func.count()).select_from(UserSession)
        )
        assert count == 0


@pytest.mark.asyncio
async def test_login_rate_limited_after_max_requests(session_factory):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)
    limiter = FixedWindowRateLimiter(max_requests=2, window_seconds=60)

    async with session_factory() as session:
        service = build_auth_service(session, limiter)
        assert await service.login(login_data(email, PASSWORD))
        assert await service.login(login_data(email, PASSWORD))
        with pytest.raises(RateLimitExceededError):
            await service.login(login_data(email, PASSWORD))


@pytest.mark.asyncio
async def test_login_rate_limit_is_per_email(session_factory):
    email_a = f"login-{uuid4().hex}@example.com"
    email_b = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email_a)
    await create_user(session_factory, email_b)
    limiter = FixedWindowRateLimiter(max_requests=1, window_seconds=60)

    async with session_factory() as session:
        service = build_auth_service(session, limiter)
        assert await service.login(login_data(email_a, PASSWORD))
        with pytest.raises(RateLimitExceededError):
            await service.login(login_data(email_a, PASSWORD))
        assert await service.login(login_data(email_b, PASSWORD))


@pytest.mark.asyncio
async def test_rate_limited_login_skips_password_verification(
    session_factory, monkeypatch
):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)
    limiter = FixedWindowRateLimiter(max_requests=1, window_seconds=60)

    calls: list[str] = []
    real_verify = auth_service_module.verify_password_async

    async def spy(plain, hashed):
        calls.append(plain)
        return await real_verify(plain, hashed)

    monkeypatch.setattr(auth_service_module, "verify_password_async", spy)

    async with session_factory() as session:
        service = build_auth_service(session, limiter)
        await service.login(login_data(email, PASSWORD))
        assert len(calls) == 1

        with pytest.raises(RateLimitExceededError):
            await service.login(login_data(email, PASSWORD))
        assert len(calls) == 1


@pytest.mark.asyncio
async def test_login_rate_limit_uses_normalized_email(session_factory):
    email = f"login-{uuid4().hex}@example.com"
    await create_user(session_factory, email)
    limiter = FixedWindowRateLimiter(max_requests=1, window_seconds=60)

    async with session_factory() as session:
        service = build_auth_service(session, limiter)
        assert await service.login(login_data(email.upper(), PASSWORD))
        with pytest.raises(RateLimitExceededError):
            await service.login(login_data(email, PASSWORD))
