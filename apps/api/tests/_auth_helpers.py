from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bootstrap.composition import build_auth_service
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.modules.identity.application.auth_schemas import LoginRequest
from app.modules.identity.application.user_schemas import RegisterRequest

API_TEST_PASSWORD = "api-test-password-2026"


async def create_user_with_token(
    factory: async_sessionmaker[AsyncSession],
    email: str,
    password: str = API_TEST_PASSWORD,
    username: str = "接口测试用户",
) -> tuple[UUID, str]:
    """创建真实用户并登录，返回 (user_id, access_token)。"""
    limiter = FixedWindowRateLimiter(
        max_requests=10_000, window_seconds=60
    )
    async with factory() as session:
        created = await build_auth_service(session, limiter).register(
            RegisterRequest.model_validate(
                {
                    "username": username,
                    "email": email,
                    "password": password,
                }
            )
        )

    async with factory() as session:
        logged_in = await build_auth_service(session, limiter).login(
            LoginRequest.model_validate(
                {"email": email, "password": password}
            )
        )

    return created.id, logged_in.access_token
