from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import AssistantUseCaseFactoryDep, CurrentUserId, GatewayDep
from app.core.config import settings
from app.modules.assistant.application.service.run_service import run_assistant
from app.modules.assistant.schema.schemas import AgentRunRequest, AgentRunResponse

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/run", response_model=AgentRunResponse)
async def run_agent(data: AgentRunRequest, user_id: CurrentUserId, gateway: GatewayDep, factory: AssistantUseCaseFactoryDep) -> AgentRunResponse:
    if not settings.agent_write_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent 写入能力仅在本地开发环境开放",
        )
    return await run_assistant(data, user_id, gateway, factory)
