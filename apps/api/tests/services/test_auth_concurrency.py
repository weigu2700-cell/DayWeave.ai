import asyncio
from uuid import uuid4

import pytest
from asyncpg.exceptions import UniqueViolationError
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bootstrap.composition import build_auth_service
from app.core.config import settings
from app.core.exceptions import EmailAlreadyExistsError
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.infrastructure.database.models import User
from app.modules.identity.application.user_schemas import RegisterRequest

PASSWORD = "concurrent-password"


def make_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(
        max_requests=10_000, window_seconds=60
    )


def register_data(email: str) -> RegisterRequest:
    return RegisterRequest.model_validate(
        {
            "username": "并发用户",
            "email": email,
            "password": PASSWORD,
        }
    )


def make_engine():
    url = make_url(settings.database_url)
    if url.database != "dayweave_test":
        raise RuntimeError("并发测试必须使用 dayweave_test 数据库")
    return create_async_engine(url, isolation_level="READ COMMITTED")


async def count_users(factory, email: str) -> int:
    async with factory() as session:
        return await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.email == email)
        ) or 0


@pytest.mark.asyncio
async def test_concurrent_same_email_only_one_succeeds():
    """两个请求同时通过预检查，靠唯一约束保证只有一个成功。"""
    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    email = f"race-{uuid4().hex}@example.com"

    checked = asyncio.Event()
    release_a = asyncio.Event()
    tasks: list[asyncio.Task] = []

    class PausedSession(AsyncSession):
        async def scalar(self, statement, params=None, **kwargs):
            result = await super().scalar(
                statement, params=params, **kwargs
            )
            # 在预检查之后、插入之前暂停，让另一个请求也通过预检查
            if not checked.is_set():
                checked.set()
                await release_a.wait()
            return result

    async def register(session_class):
        session_factory = async_sessionmaker(
            engine,
            class_=session_class,
            expire_on_commit=False,
        )
        async with session_factory() as session:
            return await build_auth_service(session, make_limiter()).register(
                register_data(email)
            )

    try:
        task_a = asyncio.create_task(register(PausedSession))
        tasks.append(task_a)
        await asyncio.wait_for(checked.wait(), timeout=5)

        task_b = asyncio.create_task(register(AsyncSession))
        tasks.append(task_b)
        result_b = await asyncio.wait_for(task_b, timeout=10)
        assert result_b.email == email

        release_a.set()
        with pytest.raises(EmailAlreadyExistsError):
            await asyncio.wait_for(task_a, timeout=10)

        assert await count_users(factory, email) == 1
    finally:
        release_a.set()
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
async def test_concurrent_case_variant_emails_only_one_succeeds():
    """大小写不同的同一邮箱并发注册，规范化后仍只能成功一个。"""
    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    local = uuid4().hex
    first_email = f"case-{local}@example.com"
    second_email = f"CASE-{local}@EXAMPLE.COM"
    normalized = first_email.lower()

    tasks: list[asyncio.Task] = []

    async def register(email):
        async with factory() as session:
            return await build_auth_service(session, make_limiter()).register(
                register_data(email)
            )

    try:
        task_a = asyncio.create_task(register(first_email))
        task_b = asyncio.create_task(register(second_email))
        tasks.extend([task_a, task_b])

        results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=10,
        )
        successes = [
            item for item in results
            if not isinstance(item, BaseException)
        ]
        conflicts = [
            item for item in results
            if isinstance(item, EmailAlreadyExistsError)
        ]

        assert len(successes) == 1
        assert len(conflicts) == 1
        assert [type(item) for item in results if isinstance(item, BaseException)] == [
            EmailAlreadyExistsError
        ]
        assert await count_users(factory, normalized) == 1
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        async with factory() as session:
            async with session.begin():
                await session.execute(
                    delete(User).where(User.email == normalized)
                )
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_different_emails_all_succeed():
    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)
    emails = [f"multi-{uuid4().hex}@example.com" for _ in range(5)]

    async def register(email):
        async with factory() as session:
            return await build_auth_service(session, make_limiter()).register(
                register_data(email)
            )

    try:
        results = await asyncio.wait_for(
            asyncio.gather(*(register(email) for email in emails)),
            timeout=15,
        )
        assert len(results) == len(emails)
        assert {item.email for item in results} == set(emails)
        for email in emails:
            assert await count_users(factory, email) == 1
    finally:
        async with factory() as session:
            async with session.begin():
                await session.execute(
                    delete(User).where(User.email.in_(emails))
                )
        await engine.dispose()


@pytest.mark.asyncio
async def test_non_email_unique_violation_is_not_converted(session_factory):
    """其他约束冲突必须原样抛出，不能被误判成邮箱重复。"""
    cause = UniqueViolationError("duplicate key")
    cause.constraint_name = "users_pkey"
    wrapped = UniqueViolationError("wrapped")
    wrapped.__cause__ = cause
    original = IntegrityError("INSERT INTO users", {}, wrapped)

    async with session_factory() as session:
        service = build_auth_service(session, make_limiter())

        def raise_other(user):
            raise original

        service.user_repository.add = raise_other

        with pytest.raises(IntegrityError) as caught:
            await service.register(
                register_data(f"other-{uuid4().hex}@example.com")
            )

    assert caught.value is original


@pytest.mark.asyncio
async def test_non_unique_integrity_error_is_not_converted(session_factory):
    """非 23505 的完整性错误也必须原样抛出。"""
    cause = Exception("check violation")
    cause.constraint_name = "users_email_key"
    wrapped = Exception("wrapped")
    wrapped.__cause__ = cause
    original = IntegrityError("INSERT INTO users", {}, wrapped)

    async with session_factory() as session:
        service = build_auth_service(session, make_limiter())

        def raise_other(user):
            raise original

        service.user_repository.add = raise_other

        with pytest.raises(IntegrityError) as caught:
            await service.register(
                register_data(f"check-{uuid4().hex}@example.com")
            )

    assert caught.value is original
