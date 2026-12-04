from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.dependencies import AgendaDep, CurrentUserId

from app.modules.planning.application.agenda_schemas import AgendaItemResponse, AgendaItemRequest


router = APIRouter(
    prefix="/agenda",
    tags=["agenda"],
)

@router.get("",
    response_model=list[AgendaItemResponse],
    status_code=status.HTTP_200_OK,
)
async def get_agendas(
        service: AgendaDep,
        user_id: CurrentUserId,
        data: Annotated[AgendaItemRequest, Query()],
):
    return await service.list_agenda(
        user_id,
        data.windows_start,
        data.windows_end
    )
