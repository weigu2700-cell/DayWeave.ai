from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Header,
    HTTPException,
    Query,
    status,
)
from app.api.dependencies import CreateTasksAndScheduleDep, CurrentUserId, SchedulingDep, TaskDep
from app.modules.planning.application.create_tasks_models import CreateTaskCommand, CreateTasksAndScheduleRequest
from app.core.idempotency import build_request_hash
from app.modules.planning.domain.engine.models import TimeRange as SchedulingRange
from app.modules.planning.application.scheduling_protocol import AutoSchedulingRequest
from app.core.exceptions import (
    InvalidTaskTimeError,
    ScheduleConflictError,
    TaskCreateIdempotencyConflictError,
    TaskNotFoundError,
)
from app.modules.planning.application.scheduling_schemas import ScheduleTaskRequest, TaskTimeBlockResponse
from app.modules.tasks.application.task_schemas import (
    TaskConstraintsUpdateRequest,
    TaskConstraintsUpdateResponse,
    TaskCreate,
    TaskListItem,
    TaskBasicUpdateRequest,
    TaskUpdateRequest,
    TaskResponse,
)

from app.modules.planning.application.task_scheduling_schemas import (
    CreateTaskAndScheduleRequest, CreateTaskAndScheduleResponse, TaskSchedulingResponse,
)

router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
)


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    data: TaskCreate,
    service: TaskDep,
    user_id: CurrentUserId,
    idempotency_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
):

    try:
        if idempotency_key is not None:
            return await service.create_task_idempotently(
                data=data,
                user_id=user_id,
                idempotency_key=idempotency_key,
            )
        return await service.create_task(
            data=data,
            user_id=user_id,
        )
    except InvalidTaskTimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except TaskCreateIdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/create-and-schedule", response_model=CreateTaskAndScheduleResponse, status_code=201)
async def create_task_and_schedule(
    data: CreateTaskAndScheduleRequest,
    use_case: CreateTasksAndScheduleDep,
    user_id: CurrentUserId,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> CreateTaskAndScheduleResponse:
    planning = None
    if data.planning is not None:
        window = data.planning.window
        planning = AutoSchedulingRequest(
            window=SchedulingRange(window.start_at, window.end_at),
            availability=tuple(SchedulingRange(slot.start_at, slot.end_at) for slot in data.planning.availability),
        )
    result = await use_case(CreateTasksAndScheduleRequest(
        user_id=user_id,
        commands=(CreateTaskCommand(data.task, idempotency_key, build_request_hash(data)),),
        planning_request=planning,
    ))
    creation, = result.creations
    if creation.state == "failed":
        code = 409 if creation.reason == "idempotency_conflict" else 400
        raise HTTPException(code, creation.error)
    if creation.task_id is None:
        raise HTTPException(503, "任务创建结果暂时无法确认，请使用原幂等键和原参数重试")

    scheduling = result.scheduling
    if scheduling is None:
        schedule_response = TaskSchedulingResponse(
            state=result.scheduling_state,
            reason=result.scheduling_reason,
        )
    else:
        summary, = scheduling.plan.summaries
        schedule_response = TaskSchedulingResponse(
            state="succeeded",
            reason=summary.reason,
            coverage=summary.coverage,
            allocated_minutes=summary.allocated_minutes,
            unallocated_minutes=summary.unallocated_minutes,
            block_ids=scheduling.persisted_block_ids,
        )
    return CreateTaskAndScheduleResponse(task_id=creation.task_id, scheduling=schedule_response)


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
)
async def get_task(
    task_id: UUID,
    service: TaskDep,
    user_id: CurrentUserId,
):

    try:
        return await service.query_task(
            task_id=task_id,
            user_id=user_id,
        )
    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc



@router.post(
    "/{task_id}/schedule",
    response_model=TaskTimeBlockResponse,
    status_code=status.HTTP_201_CREATED,
)
async def schedule_task(
    task_id: UUID,
    data: ScheduleTaskRequest,
    service: SchedulingDep,
    user_id: CurrentUserId,
):

    try:
        task_time_block = await service.schedule_task(
            task_id=task_id,
            user_id=user_id,
            window_start=data.window_start,
            window_end=data.window_end,
        )

    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ScheduleConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if task_time_block is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="当前时间窗口内没有可行的排程时间",
        )

    return task_time_block


@router.get(
    "",
    response_model=list[TaskListItem],
    status_code=status.HTTP_200_OK,
)
async def get_tasks(
    service: TaskDep,
    user_id: CurrentUserId,
):
    return await service.list_tasks_with_schedule(user_id)



@router.patch(
    "/{task_id}/status",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
)
async def update_task(
    task_id: UUID,
    service: TaskDep,
    user_id: CurrentUserId,
    task_status: Annotated[str, Query()],
):
    try:
        return await service.change_task_status(
            task_id=task_id,
            user_id=user_id,
            status=task_status,
        )
    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    
@router.patch(
    "/{task_id}/constraints",
    response_model=TaskConstraintsUpdateResponse,
    status_code=status.HTTP_200_OK,
)
@router.patch(
    "/{task_id}/schedule",
    include_in_schema=False,
    response_model=TaskConstraintsUpdateResponse,
    status_code=status.HTTP_200_OK,
)
async def update_task_schedule(
    task_id: UUID,
    data: TaskConstraintsUpdateRequest,
    service: TaskDep,
    user_id: CurrentUserId,
):
    try:
        return await service.update_task_constraints(
            task_id=task_id,
            user_id=user_id,
            data=data,
        )
    except TaskNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task_info(
    task_id: UUID,
    data: TaskBasicUpdateRequest,
    service: TaskDep,
    user_id: CurrentUserId,
):
    try:
        return await service.update_task_info(
            task_id=task_id,
            user_id=user_id,
            data=TaskUpdateRequest.model_validate(data.model_dump(exclude_unset=True)),
        )
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{task_id}/edit", response_model=TaskConstraintsUpdateResponse)
async def edit_task(
    task_id: UUID,
    data: TaskUpdateRequest,
    service: TaskDep,
    user_id: CurrentUserId,
):
    try:
        return await service.edit_task(task_id=task_id, user_id=user_id, data=data)
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
