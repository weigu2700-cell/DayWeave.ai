from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import (
    AssistantUseCaseFactoryDep,
    ConversationServiceFactoryDep,
    CurrentUserId,
    GatewayDep,
    MessageDep,
)
from app.core.config import settings
from app.core.exceptions import ConversationBusyError, ConversationNotFoundError
from app.modules.assistant.application.service.conversation_run_service import (
    run_conversation_assistant,
)
from app.modules.assistant.schema.schemas import AgentRunResponse
from app.modules.conversations.schema.conversation_schema import (
    ConversationCreate,
    ConversationList,
)
from app.modules.conversations.schema.message_schema import MessageRead
from app.modules.conversations.schema.run_schema import ConversationRunRequest

router = APIRouter(
    prefix="/conversations",
    tags=["conversations"],
    responses={401: {"description": "缺少或无效的登录凭证"}},
)


def require_agent_write_enabled() -> None:
    if not settings.agent_write_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent 写入能力仅在本地开发环境开放",
        )


AgentWriteEnabled = Annotated[None, Depends(require_agent_write_enabled)]


@router.post("", response_model=ConversationList, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    data: ConversationCreate,
    user_id: CurrentUserId,
    factory: ConversationServiceFactoryDep,
) -> ConversationList:
    async with factory() as service:
        conversation = await service.create_conversation(user_id, data)
        return ConversationList.model_validate(conversation)


@router.get("", response_model=list[ConversationList])
async def list_conversations(
    user_id: CurrentUserId,
    factory: ConversationServiceFactoryDep,
) -> list[ConversationList]:
    async with factory() as service:
        conversations = await service.list_conversations(user_id)
        return [ConversationList.model_validate(item) for item in conversations]


@router.get("/{conversation_id}/messages", response_model=list[MessageRead], responses={404: {"description": "会话不存在"}})
async def list_messages(
    conversation_id: UUID,
    user_id: CurrentUserId,
    service: MessageDep,
) -> list[MessageRead]:
    try:
        messages = await service.list_messages(conversation_id, user_id)
        return [MessageRead.model_validate(item) for item in messages]
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="对话不存在") from exc


@router.post(
    "/{conversation_id}/runs",
    response_model=AgentRunResponse,
    responses={403: {"description": "Agent 写入能力未启用"}, 404: {"description": "会话不存在"}, 409: {"description": "会话已有运行中的消息"}, 503: {"description": "AI 服务暂不可用"}},
)
async def create_run(
    conversation_id: UUID,
    data: ConversationRunRequest,
    user_id: CurrentUserId,
    enabled: AgentWriteEnabled,
    gateway: GatewayDep,
    conversation_factory: ConversationServiceFactoryDep,
    use_case_factory: AssistantUseCaseFactoryDep,
) -> AgentRunResponse:
    try:
        return await run_conversation_assistant(
            conversation_id=conversation_id,
            data=data,
            user_id=user_id,
            gateway=gateway,
            conversation_service_factory=conversation_factory,
            use_case_factory=use_case_factory,
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=404, detail="对话不存在") from exc
    except ConversationBusyError as exc:
        raise HTTPException(status_code=409, detail="有正在响应的消息") from exc
