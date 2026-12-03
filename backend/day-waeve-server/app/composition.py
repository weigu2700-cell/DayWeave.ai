from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.task.create_tasks_and_schedule import (
    CreateTasksAndSchedule,
)
from app.repositories.agenda_repository import AgendaRepository
from app.repositories.calendar_event_repository import CalendarEventRepository
from app.repositories.occupancy_repository import OccupancyRepository
from app.repositories.task_create_request_repository import TaskCreateRequestRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.task_time_block_repository import TaskTimeBlockRepository
from app.repositories.user_repository import UserRepository
from app.repositories.user_session_repository import UserSessionRepository
from app.services.agenda_service import AgendaService
from app.services.auth_service import AuthService
from app.services.planning_service import PlanningService
from app.services.protocol.auth_protocol import LoginRateLimiter
from app.services.protocol.task_protocol import TaskReader
from app.services.scheduling_service import SchedulingService
from app.services.task_create_request_service import TaskCreateRequestService
from app.services.task_service import TaskService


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


def build_agenda_service(session: AsyncSession) -> AgendaService:
    return AgendaService(AgendaRepository(session))


@asynccontextmanager
async def open_task_reader(
    session_factory: Callable[[], AbstractAsyncContextManager[AsyncSession]],
) -> AsyncIterator[TaskReader]:
    # Agent 每次调用独立打开 Session，并在返回工具结果前关闭。
    async with session_factory() as session:
        yield build_task_service(session)

@asynccontextmanager
async def open_create_tasks_and_schedule(
    session_factory: Callable[
        [], AbstractAsyncContextManager[AsyncSession]
    ],
) -> AsyncIterator[CreateTasksAndSchedule]:

    async with session_factory() as session:
        yield build_create_tasks_and_schedule(session)