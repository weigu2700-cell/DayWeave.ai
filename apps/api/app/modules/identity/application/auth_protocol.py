from typing import Protocol
from uuid import UUID

from app.modules.identity.application.auth_schemas import LoginRequest, LoginResponse
from app.modules.identity.application.user_schemas import RegisterRequest, UserResponse


class LoginRateLimiter(Protocol):
    def allow(self, key: str) -> bool: ...


class AuthOperations(Protocol):
    async def register(self, data: RegisterRequest) -> UserResponse: ...

    async def login(self, form_data: LoginRequest) -> LoginResponse: ...

    async def resolve_user_id(self, token_hash: str) -> UUID | None: ...

    async def get_current_user(self, user_id: UUID) -> UserResponse | None: ...

    async def logout(self, token_hash: str) -> None: ...
