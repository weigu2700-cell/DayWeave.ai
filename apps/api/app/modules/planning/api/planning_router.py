from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from app.api.dependencies import CurrentUserId, PlanningDep
from app.core.exceptions import TaskNotFoundError, ScheduleConflictError
from app.modules.planning.application.planning_schemas import CalendarEventCreate, CalendarEventUpdate, CalendarEventResponse, TimeRange
from app.modules.planning.application.planning_schemas import CalendarEventReplanRequest, CalendarEventReplanResponse
from app.modules.planning.application.scheduling_schemas import TaskTimeBlockResponse

router = APIRouter(tags=["Planning"])


async def result(call):
    try:
        return await call
    except TaskNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ScheduleConflictError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/calendar-events", response_model=CalendarEventResponse, status_code=201)
async def create_event(data: CalendarEventCreate, service: PlanningDep, user_id: CurrentUserId):
    return await result(service.create_event(user_id, data))


@router.post("/calendar-events/replan", response_model=CalendarEventReplanResponse, status_code=201)
async def create_event_with_replanning(
    data: CalendarEventReplanRequest, service: PlanningDep, user_id: CurrentUserId,
):
    return await result(service.create_event_with_replanning(user_id, data))


@router.get("/calendar-events/{event_id}", response_model=CalendarEventResponse)
async def get_event(event_id: UUID, service: PlanningDep, user_id: CurrentUserId):
    return await result(service.get_event(event_id, user_id))


@router.patch("/calendar-events/{event_id}", response_model=CalendarEventResponse)
async def update_event(event_id: UUID, data: CalendarEventUpdate, service: PlanningDep, user_id: CurrentUserId):
    return await result(service.update_event(event_id, user_id, data))


@router.delete("/calendar-events/{event_id}", status_code=204)
async def delete_event(event_id: UUID, service: PlanningDep, user_id: CurrentUserId):
    await result(service.delete_event(event_id, user_id))
    return Response(status_code=204)


@router.get("/task-blocks/{block_id}", response_model=TaskTimeBlockResponse)
async def get_block(block_id: UUID, service: PlanningDep, user_id: CurrentUserId):
    block, _ = await result(service.get_block(block_id, user_id))
    return block


@router.patch("/task-blocks/{block_id}", response_model=TaskTimeBlockResponse)
async def move_block(block_id: UUID, data: TimeRange, service: PlanningDep, user_id: CurrentUserId):
    return await result(service.move_block(block_id, user_id, data))


@router.delete("/task-blocks/{block_id}", response_model=TaskTimeBlockResponse)
async def cancel_block(block_id: UUID, service: PlanningDep, user_id: CurrentUserId):
    return await result(service.cancel_block(block_id, user_id))
