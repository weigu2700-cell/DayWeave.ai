import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import partial
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import UnboundExecutionError
from sqlalchemy.ext.asyncio import AsyncSession

from app.bootstrap.composition import build_task_service, open_task_reader
from app.agent.context.execution_context import ExecutionContext
from app.agent.runtime.runtime import AgentRuntime
from app.agent.runtime.models import AgentRunStatus, AgentStopReason
from app.agent.protocol import LLMFunctionCall, LLMRequest, LLMResponse, LLMToolResult
from app.modules.assistant.tools.get_task import build_get_task_tool
from app.agent.tools.executor import ToolExecutor
from app.agent.tools.registry import ToolRegistry
from app.infrastructure.database.models import User
from app.modules.tasks.application.task_schemas import TaskCreate
from tests.agent._execution_context import TEST_CONTEXT
from tests.agent._test_runtime_integration_harness import FakeGateway, assert_stats


def task_call(task_id: UUID) -> LLMFunctionCall:
    return LLMFunctionCall(
        name="get_task",
        call_id="get_task_1",
        arguments=json.dumps({"task_id": str(task_id)}),
    )


@pytest.mark.asyncio
async def test_get_task_authorizes_with_real_database_and_closes_each_session(session_factory):
    owner_id, other_id = uuid4(), uuid4()
    deadline = datetime(2026, 12, 1, 18, tzinfo=timezone.utc)
    async with session_factory() as seed_session:
        async with seed_session.begin():
            seed_session.add_all([
                User(
                    id=user_id, display_name="测试用户", email=f"test-{user_id.hex}@example.com",
                    password_hash="test-only", timezone="UTC",
                )
                for user_id in (owner_id, other_id)
            ])
        task = await build_task_service(seed_session).create_task(
            TaskCreate(title="仅本人可见", estimated_minutes=45, deadline_at=deadline),
            user_id=owner_id,
        )

    opened: list[AsyncSession] = []
    closed: list[AsyncSession] = []

    @asynccontextmanager
    async def tool_session() -> AsyncIterator[AsyncSession]:
        session = session_factory()
        opened.append(session)
        try:
            async with session:
                yield session
        finally:
            assert not session.in_transaction()
            closed.append(session)

    register = ToolRegistry()
    register.register_tool(build_get_task_tool(partial(open_task_reader, tool_session)))
    executor = ToolExecutor(register)
    invocation = task_call(task.id)
    final = LLMResponse(response_id="final", status="completed", model="fake", text="已找到任务")
    gateway = FakeGateway(
        LLMResponse(response_id="tool", status="completed", model="fake", text="", output_items=[invocation]),
        final,
    )
    result = await AgentRuntime(gateway, executor).run(
        LLMRequest(input_text="查看任务", tools=register.list_definitions()),
        context=ExecutionContext(user_id=owner_id),
    )

    assert result.status == AgentRunStatus.COMPLETED
    assert result.stop_reason == AgentStopReason.NO_TOOL_CALLS
    assert result.final_response == final
    assert_stats(result, 2, 1, 0)
    replay_call, replay_result = gateway.requests[1].history
    assert replay_call == invocation
    assert isinstance(replay_result, LLMToolResult)
    assert replay_result.call_id == invocation.call_id
    payload = json.loads(replay_result.output)
    assert payload["ok"] is True
    assert payload["data"]["id"] == str(task.id)
    assert payload["data"]["title"] == task.title
    assert payload["data"]["estimated_minutes"] == 45
    assert datetime.fromisoformat(payload["data"]["deadline_at"]) == deadline
    assert "user_id" not in payload["data"]

    other_context = ExecutionContext(user_id=other_id)
    forbidden = await executor.execute(invocation, context=other_context)
    missing = await executor.execute(task_call(uuid4()), context=other_context)
    assert forbidden.output == missing.output
    assert json.loads(forbidden.output) == {
        "ok": False, "error": {"code": "resource_not_found", "message": "任务不存在"},
    }
    assert len(opened) == 3
    assert opened == closed
    assert len({id(session) for session in opened}) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("arguments", [
    '{"task_id":"invalid-uuid"}',
    '{"task_id":"36742fe8-a832-40a1-867c-26c1db6240c4","user_id":"76362fa0-5a4e-4bd5-a32f-a62156fc5ecc"}',
], ids=["invalid_uuid", "forged_identity"])
async def test_get_task_rejects_invalid_arguments_before_opening_database(arguments):
    def unexpected_session():
        pytest.fail("Invalid arguments must be rejected before opening a database session")

    register = ToolRegistry()
    register.register_tool(build_get_task_tool(partial(open_task_reader, unexpected_session)))
    invocation = LLMFunctionCall(name="get_task", call_id="invalid", arguments=arguments)

    result = await ToolExecutor(register).execute(invocation, context=TEST_CONTEXT)

    assert result.call_id == invocation.call_id
    assert json.loads(result.output)["error"]["code"] == "invalid_arguments"


@pytest.mark.asyncio
async def test_get_task_does_not_map_unexpected_database_failure_to_not_found():
    register = ToolRegistry()
    register.register_tool(build_get_task_tool(partial(open_task_reader, AsyncSession)))

    with pytest.raises(UnboundExecutionError):
        await ToolExecutor(register).execute(task_call(uuid4()), context=TEST_CONTEXT)
