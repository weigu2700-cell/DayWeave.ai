"""真实模型联调：默认跳过，仅在本地开发环境显式开启。

运行条件：
  DAYWEAVE_AGENT_LIVE=1
  DASHSCOPE_API_KEY / DASHSCOPE_BASE_URL 已配置
  DATABASE_URL 指向 dayweave_test

示例：
  DAYWEAVE_AGENT_LIVE=1 .venv/bin/python -m pytest -q tests/api/test_agent_live.py
"""

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from openai import AsyncOpenAI

from app.agent.gateway.providers.openai_responses import OpenAICompatibleGateway
from app.api.dependencies import get_llm_gateway
from app.api import dependencies as agent_api
from app.bootstrap.composition import build_create_tasks_and_schedule
from app.core.config import settings

LIVE_ENABLED = (
    os.getenv("DAYWEAVE_AGENT_LIVE") == "1"
    and settings.llm_api_key is not None
    and settings.llm_base_url is not None
)


def _planning_payload() -> dict:
    tz = ZoneInfo("Asia/Shanghai")
    day = datetime.now(tz).date() + timedelta(days=1)

    def at(hour: int) -> str:
        return datetime.combine(day, time(hour), tzinfo=tz).isoformat()

    return {
        "window": {"start_at": at(0), "end_at": at(23)},
        "availability": [{"start_at": at(9), "end_at": at(18)}],
    }


@pytest.mark.skipif(not LIVE_ENABLED, reason="真实模型联调需显式开启 DAYWEAVE_AGENT_LIVE=1")
@pytest.mark.asyncio
async def test_live_agent_creates_task_with_real_model(api_client_ctx, monkeypatch):
    client, _, session_factory = api_client_ctx
    monkeypatch.setattr(settings, "agent_write_enabled", True)

    @asynccontextmanager
    async def live_factory(_session_factory):
        # 复用接口测试的回滚事务，避免联调污染 dayweave_test。
        async with session_factory() as session:
            yield build_create_tasks_and_schedule(session)

    monkeypatch.setattr(agent_api, "open_create_tasks_and_schedule", live_factory)

    async with AsyncOpenAI(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout,
        max_retries=0,
    ) as ai_client:
        gateway = OpenAICompatibleGateway(
            ai_client=ai_client,
            model=settings.llm_model,
        )
        from app.main import app as fastapi_app

        fastapi_app.dependency_overrides[get_llm_gateway] = lambda: gateway

        response = await asyncio.wait_for(
            client.post(
                "/api/v1/agent/run",
                json={
                    "message": "明天帮我安排两个小时学习 Python",
                    "planning": _planning_payload(),
                },
            ),
            timeout=120,
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["business_state"] in ("reported", "unknown")
    assert body["business_result"] is not None
    assert body["business_result"]["creations"]
    assert body["business_result"]["creations"][0]["task_id"]
