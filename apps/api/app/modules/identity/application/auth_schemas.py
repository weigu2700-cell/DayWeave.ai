from typing import Literal

from pydantic import BaseModel, EmailStr, SecretStr, AwareDatetime
from app.modules.identity.application.user_schemas import UserResponse

class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: AwareDatetime
    user: UserResponse