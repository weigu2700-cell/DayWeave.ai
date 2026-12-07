"""会话 HTTP 边界：真实认证、用户隔离和会话持久化。"""
import asyncio
from functools import partial
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agent.protocol import LLMResponse
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.api.dependencies import get_conversation_service_factory, get_llm_gateway
from app.bootstrap.composition import open_conversation_service
from app.core.config import settings
from app.infrastructure.database.models import User
from app.infrastructure.database.session import get_db
from app.main import app
from app.modules.assistant.application.service import conversation_run_service
from app.modules.assistant.schema.schemas import AgentRunResponse
from tests._auth_helpers import create_user_with_token

BASE = "/api/v1/conversations"
PAYLOAD = {
    "message": "安排学习",
    "planning": {
        "window": {"start_at": "2026-12-08T00:00:00Z", "end_at": "2026-12-09T00:00:00Z"},
        "availability": [],
    },
}


@pytest_asyncio.fixture
async def conversation_client(api_client_ctx, monkeypatch):
    client, user_id, factory = api_client_ctx
    app.dependency_overrides[get_conversation_service_factory] = lambda: partial(open_conversation_service, factory)
    app.dependency_overrides[get_llm_gateway] = lambda: object()
    monkeypatch.setattr(settings, "agent_write_enabled", True)
    try:
        yield client, user_id, factory
    finally:
        app.dependency_overrides.pop(get_conversation_service_factory, None)
        app.dependency_overrides.pop(get_llm_gateway, None)


@pytest.mark.asyncio
async def test_authentication_and_user_isolation(conversation_client):
    client, user_id, factory = conversation_client
    created = await client.post(BASE, json={"title": "学习"})
    assert created.status_code == 201
    conversation = created.json()
    assert conversation["user_id"] == str(user_id)
    own = await client.get(BASE)
    assert [item["id"] for item in own.json()] == [conversation["id"]]
    assert (await client.get(f'{BASE}/{conversation["id"]}/messages')).json() == []
    other_id, token = await create_user_with_token(factory, f"other-{uuid4().hex}@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get(BASE, headers=headers)).json() == []
    assert (await client.get(f'{BASE}/{conversation["id"]}/messages', headers=headers)).status_code == 404
    assert (await client.post(f'{BASE}/{conversation["id"]}/runs', headers=headers, json=PAYLOAD)).status_code == 404
    assert (await client.get(f"{BASE}/{uuid4()}/messages")).status_code == 404
    assert (await client.post(f"{BASE}/{uuid4()}/runs", json=PAYLOAD)).status_code == 404
    assert other_id != user_id
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as anonymous:
        for method, path, body in [
            ("POST", BASE, {}), ("GET", BASE, None),
            ("GET", f'{BASE}/{conversation["id"]}/messages', None),
            ("POST", f'{BASE}/{conversation["id"]}/runs', PAYLOAD),
        ]:
            assert (await anonymous.request(method, path, json=body)).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("run_status,reason", [
    (AgentRunStatus.COMPLETED, AgentStopReason.NO_TOOL_CALLS),
    (AgentRunStatus.STOPPED, AgentStopReason.RUN_TIMEOUT),
    (AgentRunStatus.FAILED, AgentStopReason.INTERNAL_ERROR),
])
async def test_persisted_run_status_is_http_success(conversation_client, monkeypatch, run_status, reason):
    client, _, _ = conversation_client
    conversation_id = (await client.post(BASE, json={})).json()["id"]

    async def fake_run(*args, **kwargs):
        return AgentRunResponse(
            run_id=kwargs["execution"].run_id, status=run_status, stop_reason=reason,
            text="已处理", business_state="not_attempted", business_result=None,
        )

    monkeypatch.setattr(conversation_run_service, "run_assistant", fake_run)
    response = await client.post(f"{BASE}/{conversation_id}/runs", json=PAYLOAD)
    assert response.status_code == 200
    assert response.json()["status"] == run_status.value
    history = (await client.get(f"{BASE}/{conversation_id}/messages")).json()
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert [item["sequence"] for item in history] == [1, 2]
    assert history[1]["run_status"] == run_status.value
    assert history[1]["stop_reason"] == reason.value
    assert history[1]["run_id"] == response.json()["run_id"]


@pytest.mark.asyncio
async def test_run_validation_and_disabled_gate(conversation_client, monkeypatch):
    client, _, _ = conversation_client
    conversation_id = (await client.post(BASE, json={})).json()["id"]
    url = f"{BASE}/{conversation_id}/runs"
    assert (await client.post(url, json={**PAYLOAD, "message": "  \n\t"})).status_code == 422
    for field, value in [("run_id", str(uuid4())), ("role", "assistant"), ("business_result", {}), ("user_id", str(uuid4()))]:
        assert (await client.post(url, json={**PAYLOAD, field: value})).status_code == 422
    assert (await client.post(BASE, json={"user_id": str(uuid4())})).status_code == 422
    app.dependency_overrides.pop(get_llm_gateway, None)
    monkeypatch.setattr(app.state, "llm_gateway", None, raising=False)
    assert (await client.post(url, json=PAYLOAD)).status_code == 503
    monkeypatch.setattr(settings, "agent_write_enabled", False)
    assert (await client.post(url, json=PAYLOAD)).status_code == 403
    assert (await client.get(f"{BASE}/{conversation_id}/messages")).json() == []


@pytest.mark.asyncio
async def test_real_runtime_receives_prior_conversation(conversation_client):
    client, _, _ = conversation_client
    conversation_id = (await client.post(BASE, json={})).json()["id"]

    class Gateway:
        def __init__(self):
            self.requests = []

        async def generate(self, request):
            self.requests.append(request)
            return LLMResponse(response_id="test", model="test", status="completed", text="学习什么？")

    gateway = Gateway()
    app.dependency_overrides[get_llm_gateway] = lambda: gateway
    first = await client.post(f"{BASE}/{conversation_id}/runs", json=PAYLOAD)
    second = await client.post(f"{BASE}/{conversation_id}/runs", json={**PAYLOAD, "message": "学习 Python"})
    assert first.status_code == second.status_code == 200
    history = gateway.requests[1].conversation_history
    assert [item.role for item in history] == ["user", "assistant"]
    assert history[0].content == "安排学习"
    assert history[1].content.startswith("学习什么？")
    assert 'business_state: "not_attempted"' in history[1].content
    assert len((await client.get(f"{BASE}/{conversation_id}/messages")).json()) == 4


@pytest.mark.asyncio
async def test_concurrent_run_returns_conflict(monkeypatch):
    url = make_url(settings.database_url)
    assert url.database == "dayweave_test"
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_id = None
    entered = asyncio.Event()
    release = asyncio.Event()
    first = None

    async def db_override():
        async with factory() as session:
            yield session

    async def blocked_run(*args, **kwargs):
        entered.set()
        await release.wait()
        return AgentRunResponse(
            run_id=kwargs["execution"].run_id, status=AgentRunStatus.COMPLETED,
            stop_reason=AgentStopReason.NO_TOOL_CALLS, text="完成",
            business_state="not_attempted", business_result=None,
        )

    monkeypatch.setattr(settings, "agent_write_enabled", True)
    monkeypatch.setattr(conversation_run_service, "run_assistant", blocked_run)
    app.dependency_overrides[get_db] = db_override
    app.dependency_overrides[get_conversation_service_factory] = lambda: partial(open_conversation_service, factory)
    app.dependency_overrides[get_llm_gateway] = lambda: object()
    try:
        user_id, token = await create_user_with_token(factory, f"concurrent-{uuid4().hex}@example.com")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver", headers={"Authorization": f"Bearer {token}"}) as client:
            conversation_id = (await client.post(BASE, json={})).json()["id"]
            url_path = f"{BASE}/{conversation_id}/runs"
            first = asyncio.create_task(client.post(url_path, json=PAYLOAD))
            await asyncio.wait_for(entered.wait(), timeout=3)
            conflict = await asyncio.wait_for(client.post(url_path, json=PAYLOAD), timeout=3)
            assert conflict.status_code == 409
            release.set()
            assert (await first).status_code == 200
            history = (await client.get(f"{BASE}/{conversation_id}/messages")).json()
            assert len(history) == 2
    finally:
        release.set()
        if first is not None and not first.done():
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_conversation_service_factory, None)
        app.dependency_overrides.pop(get_llm_gateway, None)
        if user_id is not None:
            async with factory() as session, session.begin():
                await session.execute(delete(User).where(User.id == user_id))
        await engine.dispose()
