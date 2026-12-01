from app.agent.gateway.providers.openai_responses import OpenAICompatibleGateway
from app.agent.gateway.protocol import LLMGateway
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from openai import AsyncOpenAI
from app.agent.tools.handlers.get_task import build_get_task_tool
from app.agent.tools.registry import ToolRegistry
from app.api.validation_errors import register_validation_error_handler
from app.api.v1.router import api_router
from app.composition import open_task_reader
from app.core.config import settings
from app.db.session import SessionLocal

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:

    app.state.llm_gateway = None
    tool_register = ToolRegistry()
    tool_register.register_tool(build_get_task_tool(partial(open_task_reader, SessionLocal)))
    app.state.agent_tool_register = tool_register

    api_key = settings.llm_api_key
    base_url = settings.llm_base_url

    if api_key is None and base_url is None:
        yield
        return

    if (
        api_key is None
        or not api_key.get_secret_value().strip()
        or base_url is None
        or not base_url.strip()
    ):
        raise RuntimeError("LLM 服务配置不完整")

    async with AsyncOpenAI(
        api_key=api_key.get_secret_value(),
        base_url=base_url,
        timeout=settings.llm_timeout,
        max_retries=0,
    ) as ai_client:

        gateway: LLMGateway = OpenAICompatibleGateway(
            ai_client=ai_client,
            model=settings.llm_model,
        )

        app.state.llm_gateway = gateway

        try:
            yield
        finally:
            app.state.llm_gateway = None
app = FastAPI(
    title="DayWeave API",
    version="0.1.0",
    lifespan=lifespan,
)
register_validation_error_handler(app)

app.router.include_router(api_router,prefix="/api/v1")
