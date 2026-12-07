from app.modules.conversations.application.service.conversation_service import ConversationService
from app.modules.conversations.application.service.message_service import MessageService
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.planning.application.service.create_tasks_and_schedule import (
    CreateTasksAndSchedule,
)
from app.modules.planning.infrastructure.agenda_repository import AgendaRepository
from app.modules.planning.infrastructure.calendar_event_repository import CalendarEventRepository
from app.modules.planning.infrastructure.occupancy_repository import OccupancyRepository
from app.modules.tasks.infrastructure.task_create_request_repository import TaskCreateRequestRepository
from app.modules.tasks.infrastructure.task_repository import TaskRepository
from app.modules.planning.infrastructure.task_time_block_repository import TaskTimeBlockRepository
from app.modules.identity.infrastructure.user_repository import UserRepository
from app.modules.identity.infrastructure.user_session_repository import UserSessionRepository
from app.modules.planning.application.service.agenda_service import AgendaService
from app.modules.identity.application.service.auth_service import AuthService
from app.modules.planning.application.service.planning_service import PlanningService
from app.modules.identity.application.auth_protocol import LoginRateLimiter
from app.modules.tasks.application.task_protocol import TaskReader
from app.modules.planning.application.service.scheduling_service import SchedulingService
from app.modules.tasks.application.service.task_create_request_service import TaskCreateRequestService
from app.modules.tasks.application.service.task_service import TaskService


def build_auth_service(session: AsyncSession, rate_limiter: LoginRateLimiter) -> AuthService:
    return AuthService(
        session,
        rate_limiter,
        users=UserRepository(session),
        sessions=UserSessionRepository(session),
    )


def build_task_service(session: AsyncSession) -> TaskService:
    return TaskService(
        session,
        users=UserRepository(session),
        tasks=TaskRepository(session),
        blocks=TaskTimeBlockRepository(session),
        creation_requests=TaskCreateRequestService(TaskCreateRequestRepository(session)),
    )


def build_scheduling_service(session: AsyncSession) -> SchedulingService:
    return SchedulingService(
        session,
        users=UserRepository(session),
        tasks=TaskRepository(session),
        occupancy=OccupancyRepository(session),
        blocks=TaskTimeBlockRepository(session),
    )


def build_create_tasks_and_schedule(
    session: AsyncSession,
) -> CreateTasksAndSchedule:
    return CreateTasksAndSchedule(
        tasks=build_task_service(session),
        scheduling=build_scheduling_service(session),
    )


def build_planning_service(session: AsyncSession) -> PlanningService:
    return PlanningService(
        session,
        users=UserRepository(session),
        events=CalendarEventRepository(session),
        occupancy=OccupancyRepository(session),
        blocks=TaskTimeBlockRepository(session),
    )


def build_conversation_service(session: AsyncSession) -> ConversationService:
    return ConversationService(
        session,
    )


def build_message_service(session: AsyncSession) -> MessageService:
    return MessageService(session)


def build_agenda_service(session: AsyncSession) -> AgendaService:
    return AgendaService(AgendaRepository(session))


@asynccontextmanager
async def open_task_reader(
    session_factory: Callable[
        [],
        AbstractAsyncContextManager[AsyncSession]
    ],
) -> AsyncIterator[TaskReader]:
    # Agent 每次调用独立打开 Session，并在返回工具结果前关闭。
    async with session_factory() as session:
        yield build_task_service(session)

@asynccontextmanager
async def open_create_tasks_and_schedule(
    session_factory: Callable[
        [],
        AbstractAsyncContextManager[AsyncSession]
    ],
) -> AsyncIterator[CreateTasksAndSchedule]:

    async with session_factory() as session:
        yield build_create_tasks_and_schedule(session)

@asynccontextmanager
async def open_conversation_service(
        session_factory: Callable[
            [],
            AbstractAsyncContextManager[AsyncSession]
        ],
) -> AsyncIterator[ConversationService]:
    async with session_factory() as session:
        yield build_conversation_service(session)
