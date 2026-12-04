"""真实模型意图理解联调：默认跳过，需显式开启 DAYWEAVE_AGENT_LIVE=1。

Mock Gateway 的测试只验证上下文构造与业务规则，不代表模型已理解意图。
本文件用真实模型验证时间上下文与能力边界的实际表达。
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

pytestmark = pytest.mark.skipif(
    not LIVE_ENABLED,
    reason="真实模型意图理解联调需显式开启 DAYWEAVE_AGENT_LIVE=1",
)


def _planning() -> dict:
    tz = ZoneInfo("Asia/Shanghai")
    day = datetime.now(tz).date() + timedelta(days=1)

    def at(hour: int) -> str:
        return datetime.combine(day, time(hour), tzinfo=tz).isoformat()

    return {
        "window": {"start_at": at(0), "end_at": at(23)},
        "availability": [
            {"start_at": at(9), "end_at": at(12)},
            {"start_at": at(14), "end_at": at(18)},
        ],
    }


async def _run_live(api_client_ctx, monkeypatch, message: str) -> dict:
    client, _, session_factory = api_client_ctx
    monkeypatch.setattr(settings, "agent_write_enabled", True)

    @asynccontextmanager
    async def live_factory(_session_factory):
        async with session_factory() as session:
            yield build_create_tasks_and_schedule(session)

    monkeypatch.setattr(agent_api, "open_create_tasks_and_schedule", live_factory)

    async with AsyncOpenAI(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout,
        max_retries=0,
    ) as ai_client:
        gateway = OpenAICompatibleGateway(ai_client=ai_client, model=settings.llm_model)
        from app.main import app as fastapi_app

        fastapi_app.dependency_overrides[get_llm_gateway] = lambda: gateway
        try:
            response = await asyncio.wait_for(
                client.post(
                    "/api/v1/agent/run",
                    json={"message": message, "planning": _planning()},
                ),
                timeout=120,
            )
        finally:
            fastapi_app.dependency_overrides.pop(get_llm_gateway, None)

    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_live_time_constraint_uses_window_without_asking_timezone(api_client_ctx, monkeypatch):
    body = await _run_live(
        api_client_ctx, monkeypatch, "明天下午三点以后帮我安排一小时阅读。"
    )

    assert body["business_state"] == "reported"
    blocks = body["business_result"]["scheduling"]["blocks"]
    assert blocks
    tz = ZoneInfo("Asia/Shanghai")
    assert all(
        datetime.fromisoformat(block["start_at"]).astimezone(tz).hour >= 15
        for block in blocks
    )
    assert "哪个时区" not in (body.get("text") or "")


@pytest.mark.asyncio
async def test_live_update_request_points_to_workspace(api_client_ctx, monkeypatch):
    body = await _run_live(
        api_client_ctx, monkeypatch, "把刚刚创建的任务改到后天。"
    )

    text = body.get("text") or ""
    assert body["business_state"] == "not_attempted"
    assert "工作台" in text or "任务列表" in text or "日历" in text


@pytest.mark.asyncio
async def test_live_explicit_date_mismatch_is_not_ignored(api_client_ctx, monkeypatch):
    """排程窗口是明天，用户显式说后天时不得静默按明天创建。"""
    body = await _run_live(
        api_client_ctx, monkeypatch, "后天下午三点帮我安排一小时阅读。"
    )

    text = body.get("text") or ""
    assert body["business_state"] == "not_attempted"
    assert "后天" in text or "明天" in text
