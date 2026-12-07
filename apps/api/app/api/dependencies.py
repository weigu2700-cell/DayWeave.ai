import re
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.gateway.protocol import LLMGateway
from app.modules.planning.application.service.create_tasks_and_schedule import CreateTasksAndSchedule
from app.bootstrap.composition import (
    build_create_tasks_and_schedule,
    build_message_service,
    build_agenda_service,
    build_auth_service,
    build_planning_service,
    build_scheduling_service,
    build_task_service,
    open_create_tasks_and_schedule,
    open_conversation_service,
)
from app.core.config import settings
from app.infrastructure.rate_limit.fixed_window import FixedWindowRateLimiter
from app.core.security import hash_session_token
from app.infrastructure.database.session import SessionLocal, get_db
from app.modules.planning.application.agenda_protocol import AgendaQueries
from app.modules.identity.application.auth_protocol import AuthOperations
from app.modules.planning.application.planning_protocol import PlanningOperations
from app.modules.planning.application.scheduling_protocol import SchedulingOperations
from app.modules.tasks.application.task_protocol import TaskOperations
from app.modules.conversations.application.conversation_protocol import ConversationProtocol
from app.modules.conversations.application.message_protocol import MessageProtocol


SessionDep = Annotated[AsyncSession, Depends(get_db)]

# 同一进程内的登录请求共用限流器。
login_rate_limiter = FixedWindowRateLimiter(
    max_requests=settings.login_rate_limit_max_requests,
    window_seconds=settings.login_rate_limit_window_seconds,
)


async def get_auth_operations(session: SessionDep) -> AuthOperations:
    return build_auth_service(session, login_rate_limiter)


async def get_task_operations(session: SessionDep) -> TaskOperations:
    return build_task_service(session)


async def get_planning_operations(session: SessionDep) -> PlanningOperations:
    return build_planning_service(session)


async def get_scheduling_operations(session: SessionDep) -> SchedulingOperations:
    return build_scheduling_service(session)


async def get_agenda_queries(session: SessionDep) -> AgendaQueries:
    return build_agenda_service(session)


async def get_create_tasks_and_schedule(session: SessionDep) -> CreateTasksAndSchedule:
    return build_create_tasks_and_schedule(session)


CreateTasksAndScheduleDep = Annotated[CreateTasksAndSchedule, Depends(get_create_tasks_and_schedule)]


AuthDep = Annotated[AuthOperations, Depends(get_auth_operations)]
TaskDep = Annotated[TaskOperations, Depends(get_task_operations)]
PlanningDep = Annotated[PlanningOperations, Depends(get_planning_operations)]
SchedulingDep = Annotated[SchedulingOperations, Depends(get_scheduling_operations)]
AgendaDep = Annotated[AgendaQueries, Depends(get_agenda_queries)]


_SESSION_TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9_-]{43}"
)

bearer_scheme = HTTPBearer(auto_error=False)

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def get_session_token_hash(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 Bearer 凭证",
            headers=_UNAUTHORIZED_HEADERS,
        )

    token = credentials.credentials

    if _SESSION_TOKEN_PATTERN.fullmatch(token) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="凭证无效",
            headers=_UNAUTHORIZED_HEADERS,
        )
    return hash_session_token(token)


async def get_current_user_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(bearer_scheme),
    ],
    auth: AuthDep,
) -> UUID:
    token_hash = get_session_token_hash(credentials)
    user_id = await auth.resolve_user_id(token_hash)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="凭证无效或已过期",
            headers=_UNAUTHORIZED_HEADERS,
        )

    return user_id

async def get_llm_gateway(
    request: Request,
) -> LLMGateway:

    gateway: LLMGateway | None = getattr(
        request.app.state,
        "llm_gateway",
        None,
    )

    if gateway is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI 服务暂不可用",
        )

    return gateway

type CurrentUserId = Annotated[UUID, Depends(get_current_user_id)]
type GatewayDep = Annotated[LLMGateway, Depends(get_llm_gateway)]


def get_assistant_use_case_factory() -> Callable[[], AbstractAsyncContextManager[CreateTasksAndSchedule]]:
    return partial(open_create_tasks_and_schedule, SessionLocal)


AssistantUseCaseFactoryDep = Annotated[Callable[[], AbstractAsyncContextManager[CreateTasksAndSchedule]], Depends(get_assistant_use_case_factory)]


def get_conversation_service_factory() -> Callable[[], AbstractAsyncContextManager[ConversationProtocol]]:
    return partial(open_conversation_service, SessionLocal)


async def get_message_service(session: SessionDep) -> MessageProtocol:
    return build_message_service(session)


ConversationServiceFactoryDep = Annotated[
    Callable[[], AbstractAsyncContextManager[ConversationProtocol]],
    Depends(get_conversation_service_factory),
]
MessageDep = Annotated[MessageProtocol, Depends(get_message_service)]
