from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.dependencies import AuthDep, CurrentUserId, get_session_token_hash
from app.core.exceptions import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    RateLimitExceededError,
)
from app.modules.identity.application.auth_schemas import LoginRequest, LoginResponse
from app.modules.identity.application.user_schemas import RegisterRequest, UserResponse

router = APIRouter(
    prefix="/auth",
    tags=["Auth"],
)

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: RegisterRequest,
    service: AuthDep,
):
    try:
        return await service.register(data)
    except EmailAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    data: LoginRequest,
    service: AuthDep,
):
    try:
        return await service.login(data)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc

@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_me(
    service: AuthDep,
    user_id: CurrentUserId,
):
    user = await service.get_current_user(user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    token_hash: Annotated[str, Depends(get_session_token_hash)],
    service: AuthDep,
) -> Response:
    await service.logout(token_hash)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
