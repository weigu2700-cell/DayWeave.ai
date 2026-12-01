import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.agent.gateway.providers.openai_responses import OpenAICompatibleGateway
from app.core.config import settings
from app.main import app


@pytest.fixture
def configured_llm(monkeypatch):
    monkeypatch.setattr(
        settings,
        "llm_api_key",
        SecretStr("test-key"),
    )
    monkeypatch.setattr(
        settings,
        "llm_base_url",
        "https://example.invalid/v1",
    )


def test_lifespan_creates_gateway(configured_llm):
    with TestClient(app):
        assert isinstance(
            app.state.llm_gateway,
            OpenAICompatibleGateway,
        )


def test_lifespan_clears_gateway_on_shutdown(configured_llm):
    with TestClient(app):
        assert app.state.llm_gateway is not None

    assert app.state.llm_gateway is None


def test_lifespan_without_model_config(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_base_url", None)

    with TestClient(app):
        assert app.state.llm_gateway is None

    assert app.state.llm_gateway is None


def test_lifespan_registers_get_task_with_only_task_id(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "llm_base_url", None)

    with TestClient(app):
        get_task = app.state.agent_tool_register.get_tool_by_name("get_task").to_definition()

        assert get_task.parameters["properties"] == {
            "task_id": {"format": "uuid", "title": "Task Id", "type": "string"},
        }
        assert get_task.parameters["required"] == ["task_id"]
        assert get_task.parameters["additionalProperties"] is False
