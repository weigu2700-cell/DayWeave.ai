import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from pwdlib.exceptions import UnknownHashError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    RateLimitExceededError,
)
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_session_token,
    hash_password_async,
    hash_session_token,
    verify_password_async,
)
from app.modules.identity.infrastructure.user import User
from app.modules.identity.infrastructure.user_session import UserSession
from app.modules.identity.infrastructure.user_repository import UserRepository
from app.modules.identity.infrastructure.user_session_repository import UserSessionRepository
from app.modules.identity.application.auth_schemas import LoginRequest, LoginResponse
from app.modules.identity.application.user_schemas import RegisterRequest, UserResponse
from app.modules.identity.application.auth_protocol import AuthOperations, LoginRateLimiter

logger = logging.getLogger(__name__)


class AuthService(AuthOperations):
    def __init__(
        self,
        session: AsyncSession,
        rate_limiter: LoginRateLimiter,
        *,
        users: UserRepository,
        sessions: UserSessionRepository,
    ) -> None:
        self.session = session
        self.user_session_repository = sessions
        self.user_repository = users
        self.fixed_window_rate_limiter = rate_limiter

    async def register(self, data: RegisterRequest) -> UserResponse:
        email = str(data.email).strip().lower()

        password = data.password.get_secret_value()
        hashed_password = await hash_password_async(password)

        try:
            async with self.session.begin():
                if await self.user_repository.get_user_by_email(email) is not None:
                    raise EmailAlreadyExistsError("该邮箱已被注册")

                user = User(
                    email=email,
                    display_name=data.username,
                    password_hash=hashed_password,
                    timezone="UTC",
                )

                self.user_repository.add(user)
                await self.session.flush()

                response = UserResponse.model_validate(user)

        except IntegrityError as exc:
            sqlstate = getattr(exc.orig, "sqlstate", None)

            driver_error = getattr(
                exc.orig, "__cause__", None
            )

            constraint_name = getattr(
                driver_error, "constraint_name", None
            )

            if (
                    sqlstate == "23505"
                    and constraint_name == "users_email_key"
            ):
                raise EmailAlreadyExistsError(
                    "该邮箱已被注册"
                ) from exc

            raise

        return response


    async def login(self, form_data: LoginRequest) -> LoginResponse:
        email = str(form_data.email).strip().lower()
        password = form_data.password.get_secret_value()

        if not self.fixed_window_rate_limiter.allow(email):
            raise RateLimitExceededError("登录请求过于频繁，请稍后重试")

        async with self.session.begin():
            user = await self.user_repository.get_user_by_email(email)

            user_id = user.id if user is not None else None

            stored_password_hash = (
                user.password_hash
                if user is not None
                else DUMMY_PASSWORD_HASH
            )

        try:
            verified = await verify_password_async(
                password,
                stored_password_hash,
            )
            if user_id is None or not verified:
                raise InvalidCredentialsError("邮箱或密码错误")
        except UnknownHashError:
            logger.warning(
                "login.unknown_password_hash",
                extra={"security_event": "unknown_password_hash"},
            )
            await verify_password_async(
                password,
                DUMMY_PASSWORD_HASH,
            )
            raise InvalidCredentialsError("邮箱或密码错误")

        if not verified:
            raise InvalidCredentialsError("邮箱或密码错误")

        origin_token = generate_session_token()
        token_hash = hash_session_token(origin_token)

        async with self.session.begin():
            current_user = (
                await self.user_repository.get_user_by_id_for_update(
                    user_id
                )
            )

            if (
                    current_user is None
                    or current_user.password_hash != stored_password_hash
            ):
                raise InvalidCredentialsError("邮箱或密码错误")

            now = datetime.now(timezone.utc)
            expires_at = now + timedelta(
                seconds=settings.session_ttl_seconds
            )

            user_session = UserSession(
                user_id=current_user.id,
                token_hash=token_hash,
                created_at=now,
                expires_at=expires_at,
            )

            self.user_session_repository.add(user_session)
            await self.session.flush()

            response = LoginResponse(
                access_token=origin_token,
                token_type="bearer",
                expires_at=expires_at,
                user=UserResponse.model_validate(current_user),
            )

        return response

    async def resolve_user_id(self, token_hash: str) -> UUID | None:
        async with self.session.begin():
            return await self.user_session_repository.get_active_user_id(token_hash, datetime.now(timezone.utc))

    async def get_current_user(self, user_id: UUID) -> UserResponse | None:
        async with self.session.begin():
            user =  await self.user_repository.get_user_by_id(user_id)

            if user is None:
                return None
            response = UserResponse.model_validate(user)

        return response

    async def logout(self, token_hash: str) -> None:
        async with self.session.begin():
            await self.user_session_repository.revoke(token_hash, datetime.now(timezone.utc))
