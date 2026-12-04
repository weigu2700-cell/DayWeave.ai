from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.infrastructure.database.session import get_db
from app.main import app
from tests._auth_helpers import create_user_with_token


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[
    async_sessionmaker[AsyncSession]
]:
    """服务层测试用：外层事务回滚，保证用例之间数据隔离。"""
    database_url = make_url(settings.database_url)
    if database_url.database != "dayweave_test":
        raise RuntimeError("服务测试必须使用 dayweave_test 数据库")

    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                yield factory
            finally:
                if outer_transaction.is_active:
                    await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def api_client_ctx() -> AsyncIterator[
    tuple[AsyncClient, UUID, async_sessionmaker[AsyncSession]]
]:
    database_url = make_url(settings.database_url)

    # 防止接口测试误操作开发库或生产库
    if database_url.database != "dayweave_test":
        raise RuntimeError(
            "接口测试必须使用 dayweave_test 数据库"
        )

    engine = create_async_engine(database_url)

    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()

            factory = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )

            # 用真实账号登录取得 token，不再用固定 user_id 覆盖鉴权依赖。
            # 所有私有接口都走 get_current_user_id 的真实校验链路。
            user_id, token = await create_user_with_token(
                factory, f"test-{uuid4().hex}@example.com"
            )

            async def override_get_db() -> AsyncIterator[AsyncSession]:
                async with factory() as session:
                    yield session

            app.dependency_overrides[get_db] = override_get_db

            try:
                transport = ASGITransport(app=app)
                async with AsyncClient(
                    transport=transport,
                    base_url="http://testserver",
                    headers={"Authorization": f"Bearer {token}"},
                ) as client:
                    yield client, user_id, factory
            finally:
                app.dependency_overrides.clear()

            if outer_transaction.is_active:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def api_client(api_client_ctx):
    """只返回 client 与 user_id 的简化夹具，兼容已有测试。"""
    client, user_id, _ = api_client_ctx
    return client, user_id
