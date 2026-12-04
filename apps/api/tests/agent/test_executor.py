import json
from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.agent.context.execution_context import ExecutionContext
from app.agent.protocol import LLMFunctionCall, LLMToolResult
from app.agent.tools.errors import (
    ToolArgumentsError,
    ToolErrorCode,
    ToolException,
    ToolNotFoundError,
)
from app.agent.tools.executor import ToolExecutor, construct_error
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.spec import ToolSpec
from tests.agent._execution_context import TEST_CONTEXT


def test_execution_context_rejects_user_id_reassignment():
    original_user_id = TEST_CONTEXT.user_id
    other_user_id = UUID("76362fa0-5a4e-4bd5-a32f-a62156fc5ecc")

    with pytest.raises(FrozenInstanceError):
        setattr(TEST_CONTEXT, "user_id", other_user_id)

    assert TEST_CONTEXT.user_id == original_user_id


class WeatherArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=1)
    days: int = Field(default=1, ge=1, le=7)


async def noop_handler(*, context: ExecutionContext, **kwargs: object) -> object:
    return kwargs


def make_weather_call(
    name: str = "get_weather",
    arguments: str = '{"city": "深圳"}',
) -> LLMFunctionCall:
    return LLMFunctionCall(
        call_id="call_1",
        name=name,
        arguments=arguments,
    )


def make_register(handler=noop_handler) -> ToolRegistry:
    register = ToolRegistry()
    register.register_tool(
        ToolSpec(
            name="get_weather",
            description="查询天气",
            args_model=WeatherArgs,
            handler=handler,
        )
    )
    return register


# ---------------------------------------------------------------------------
# 错误类型与 payload 构造
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("exc", "expected_code", "expected_message"),
    [
        (
            ToolNotFoundError(),
            ToolErrorCode.TOOL_NOT_FOUND,
            "工具未注册",
        ),
        (
            ToolArgumentsError(),
            ToolErrorCode.INVALID_ARGUMENTS,
            "工具参数不符合要求",
        ),
    ],
)
def test_tool_exceptions_carry_code_and_message(
    exc: ToolException,
    expected_code: ToolErrorCode,
    expected_message: str,
):
    """工具异常携带稳定的 code 与可读的 message，且 message 即 str(exc)。"""
    assert isinstance(exc, ToolException)
    assert exc.code is expected_code
    assert exc.message == expected_message
    assert str(exc) == expected_message


@pytest.mark.parametrize(
    ("exc", "expected_code", "expected_message"),
    [
        (ToolNotFoundError(), "tool_not_found", "工具未注册"),
        (ToolArgumentsError(), "invalid_arguments", "工具参数不符合要求"),
    ],
)
def test_construct_error_builds_stable_payload(
    exc: ToolException,
    expected_code: str,
    expected_message: str,
):
    """construct_error 不依赖 args 顺序，产出可直接 JSON 序列化的结构。"""
    payload = construct_error(exc)

    assert payload == {
        "ok": False,
        "error": {
            "code": expected_code,
            "message": expected_message,
        },
    }
    assert json.loads(json.dumps(payload)) == payload


# ---------------------------------------------------------------------------
# 正常路径
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arguments", "expected_city", "expected_days"),
    [
        ('{"city": "深圳"}', "深圳", 1),
        ('{"city": "北京", "days": 3}', "北京", 3),
    ],
)
def test_prepare_returns_spec_and_validated_args(
    arguments: str,
    expected_city: str,
    expected_days: int,
):
    """合法工具与参数：返回对应 ToolSpec 与解析后的参数模型实例。"""
    executor = ToolExecutor(make_register())

    spec, args = executor.prepare(make_weather_call(arguments=arguments))

    assert isinstance(spec, ToolSpec)
    assert spec.name == "get_weather"
    assert spec.args_model is WeatherArgs
    assert isinstance(args, WeatherArgs)
    assert args.city == expected_city
    assert args.days == expected_days


# ---------------------------------------------------------------------------
# 异常路径
# ---------------------------------------------------------------------------


def test_prepare_raises_tool_not_found_for_unregistered_tool():
    """工具未注册：包装为 ToolNotFoundError，并保留原始 KeyError。"""
    executor = ToolExecutor(make_register())

    with pytest.raises(ToolNotFoundError, match="工具未注册") as exc_info:
        executor.prepare(make_weather_call(name="not_registered"))

    assert isinstance(exc_info.value.__cause__, KeyError)


@pytest.mark.parametrize(
    "arguments",
    [
        "",
        "{",
        "not json",
        '{"city": "深圳",}',
    ],
)
def test_prepare_raises_tool_arguments_error_for_invalid_json(
    arguments: str,
):
    """JSON 格式错误：包装为 ToolArgumentsError，保留 ValidationError。"""
    executor = ToolExecutor(make_register())

    with pytest.raises(ToolArgumentsError) as exc_info:
        executor.prepare(make_weather_call(arguments=arguments))

    assert isinstance(exc_info.value.__cause__, ValidationError)


@pytest.mark.parametrize(
    ("arguments", "expected_error_type"),
    [
        ('{"city": "", "days": 1}', "string_too_short"),
        ('{"city": "深圳", "days": 0}', "greater_than_equal"),
        ('{"city": "深圳", "days": 8}', "less_than_equal"),
    ],
)
def test_prepare_raises_tool_arguments_error_for_constraint_violation(
    arguments: str,
    expected_error_type: str,
):
    """字段约束不满足：包装为 ToolArgumentsError，保留校验详情。"""
    executor = ToolExecutor(make_register())

    with pytest.raises(ToolArgumentsError) as exc_info:
        executor.prepare(make_weather_call(arguments=arguments))

    cause = exc_info.value.__cause__
    assert isinstance(cause, ValidationError)
    assert cause.errors()[0]["type"] == expected_error_type


def test_prepare_raises_tool_arguments_error_for_extra_fields():
    """传入额外字段：包装为 ToolArgumentsError（参数模型禁止额外字段）。"""
    executor = ToolExecutor(make_register())

    with pytest.raises(ToolArgumentsError) as exc_info:
        executor.prepare(
            make_weather_call(
                arguments='{"city": "深圳", "unit": "celsius"}'
            )
        )

    cause = exc_info.value.__cause__
    assert isinstance(cause, ValidationError)
    assert cause.errors()[0]["type"] == "extra_forbidden"


# ---------------------------------------------------------------------------
# 副作用
# ---------------------------------------------------------------------------


def test_prepare_never_calls_handler():
    """整个过程不调用 handler：正常与异常路径都无业务副作用。"""
    calls: list[dict] = []

    async def spy_handler(**kwargs: object) -> object:
        calls.append(kwargs)
        return kwargs

    executor = ToolExecutor(make_register(spy_handler))

    spec, _ = executor.prepare(make_weather_call())
    assert spec.handler is spy_handler

    with pytest.raises(ToolNotFoundError):
        executor.prepare(make_weather_call(name="not_registered"))
    with pytest.raises(ToolArgumentsError):
        executor.prepare(make_weather_call(arguments="{bad json"))
    with pytest.raises(ToolArgumentsError):
        executor.prepare(
            make_weather_call(arguments='{"city": "深圳", "days": 0}')
        )
    with pytest.raises(ToolArgumentsError):
        executor.prepare(
            make_weather_call(
                arguments='{"city": "深圳", "unit": "celsius"}'
            )
        )

    assert calls == []


# ---------------------------------------------------------------------------
# invoke
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "expected_kwargs"),
    [
        ('{"city": "深圳"}', {"city": "深圳", "days": 1}),
        ('{"city": "北京", "days": 3}', {"city": "北京", "days": 3}),
    ],
)
async def test_invoke_calls_handler_with_validated_args(
    arguments: str,
    expected_kwargs: dict[str, object],
):
    """invoke 调用 handler：传入解析后的参数（含默认值），并返回其结果。"""
    calls: list[dict] = []

    contexts: list[ExecutionContext] = []

    async def spy_handler(*, context: ExecutionContext, **kwargs: object) -> object:
        contexts.append(context)
        calls.append(kwargs)
        return {"result": kwargs}

    executor = ToolExecutor(make_register(spy_handler))

    result = await executor.invoke(make_weather_call(arguments=arguments), context=TEST_CONTEXT)

    assert len(contexts) == 1
    assert contexts[0] is TEST_CONTEXT
    assert calls == [expected_kwargs]
    assert result == {"result": expected_kwargs}


@pytest.mark.asyncio
async def test_invoke_returns_handler_result_verbatim():
    """invoke 原样返回 handler 结果，不重新序列化或包装。"""
    sentinel = object()

    async def sentinel_handler(**kwargs: object) -> object:
        return sentinel

    executor = ToolExecutor(make_register(sentinel_handler))

    assert await executor.invoke(make_weather_call(), context=TEST_CONTEXT) is sentinel


@pytest.mark.asyncio
async def test_invoke_propagates_errors_without_calling_handler():
    """invoke 的失败路径：工具/参数错误向外抛出，且不触发 handler。"""
    calls: list[dict] = []

    async def spy_handler(**kwargs: object) -> object:
        calls.append(kwargs)
        return kwargs

    executor = ToolExecutor(make_register(spy_handler))

    with pytest.raises(ToolNotFoundError, match="工具未注册"):
        await executor.invoke(make_weather_call(name="not_registered"), context=TEST_CONTEXT)
    with pytest.raises(ToolArgumentsError):
        await executor.invoke(make_weather_call(arguments="{bad json"), context=TEST_CONTEXT)
    with pytest.raises(ToolArgumentsError):
        await executor.invoke(
            make_weather_call(arguments='{"city": "深圳", "days": 0}'),
            context=TEST_CONTEXT,
        )
    with pytest.raises(ToolArgumentsError):
        await executor.invoke(
            make_weather_call(
                arguments='{"city": "深圳", "unit": "celsius"}'
            ),
            context=TEST_CONTEXT,
        )

    assert calls == []


# ---------------------------------------------------------------------------
# execute
# ---------------------------------------------------------------------------


class CountingExecutor(ToolExecutor):
    """记录 invoke 调用次数，用于验证 execute 复用而非重复执行工具。"""

    def __init__(self, register: ToolRegistry) -> None:
        super().__init__(register)
        self.invoke_calls = 0

    async def invoke(self, call: LLMFunctionCall, context: ExecutionContext) -> object:
        self.invoke_calls += 1
        return await super().invoke(call, context=context)


@pytest.mark.asyncio
async def test_execute_reuses_invoke_only_once():
    """复用 invoke：invoke 与 handler 都恰好执行一次。"""
    calls: list[dict] = []

    async def spy_handler(*, context: ExecutionContext, **kwargs: object) -> object:
        calls.append(kwargs)
        return kwargs

    executor = CountingExecutor(make_register(spy_handler))

    await executor.execute(make_weather_call(), context=TEST_CONTEXT)

    assert executor.invoke_calls == 1
    assert calls == [{"city": "深圳", "days": 1}]


@pytest.mark.asyncio
async def test_execute_builds_success_result():
    """成功结果：output 是 {"ok": true, "data": handler 结果} 的 JSON。"""

    async def handler(**kwargs: object) -> object:
        return {"weather": "晴", "days": kwargs["days"]}

    executor = ToolExecutor(make_register(handler))

    result = await executor.execute(
        make_weather_call(arguments='{"city": "深圳", "days": 2}'),
        context=TEST_CONTEXT,
    )

    assert isinstance(result, LLMToolResult)
    assert json.loads(result.output) == {
        "ok": True,
        "data": {"weather": "晴", "days": 2},
    }


@pytest.mark.asyncio
async def test_execute_wraps_tool_not_found_error():
    """未注册工具：封装为带 code/message 的失败结果。"""
    executor = ToolExecutor(make_register())

    result = await executor.execute(
        make_weather_call(name="not_registered"),
        context=TEST_CONTEXT,
    )

    assert isinstance(result, LLMToolResult)
    assert json.loads(result.output) == {
        "ok": False,
        "error": {
            "code": "tool_not_found",
            "message": "工具未注册",
        },
    }
    assert "工具未注册" in result.output


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        "{bad json",
        '{"city": "深圳", "days": 0}',
        '{"city": "深圳", "unit": "celsius"}',
    ],
)
async def test_execute_wraps_tool_arguments_error(arguments: str):
    """参数错误：封装为带 code/message 的失败结果。"""
    executor = ToolExecutor(make_register())

    result = await executor.execute(make_weather_call(arguments=arguments), context=TEST_CONTEXT)

    assert isinstance(result, LLMToolResult)
    assert json.loads(result.output) == {
        "ok": False,
        "error": {
            "code": "invalid_arguments",
            "message": "工具参数不符合要求",
        },
    }


@pytest.mark.asyncio
async def test_execute_does_not_swallow_system_exceptions():
    """系统异常：handler 抛出的异常原样传播，不被转成工具结果。"""
    boom = RuntimeError("boom")

    async def failing_handler(**kwargs: object) -> object:
        raise boom

    executor = ToolExecutor(make_register(failing_handler))

    with pytest.raises(RuntimeError) as exc_info:
        await executor.execute(make_weather_call(), context=TEST_CONTEXT)

    assert exc_info.value is boom


@pytest.mark.asyncio
async def test_execute_serializes_result_with_unicode_preserved():
    """序列化：保留中文原文，不转义为 \\u 序列。"""

    async def handler(**kwargs: object) -> object:
        return {"city": kwargs["city"], "nested": [1, 2]}

    executor = ToolExecutor(make_register(handler))

    result = await executor.execute(make_weather_call(), context=TEST_CONTEXT)

    assert result.output == (
        '{"ok": true, "data": {"city": "深圳", "nested": [1, 2]}}'
    )
    assert "\\u6df1" not in result.output


@pytest.mark.asyncio
async def test_execute_rejects_non_finite_numbers():
    """序列化：NaN 不是合法 JSON，应抛出 ValueError 而非产出非法输出。"""

    async def handler(**kwargs: object) -> object:
        return {"score": float("nan")}

    executor = ToolExecutor(make_register(handler))

    with pytest.raises(ValueError):
        await executor.execute(make_weather_call(), context=TEST_CONTEXT)


@pytest.mark.asyncio
async def test_execute_preserves_original_call_id():
    """保留原始 call_id，且结果为 tool_result 类型。"""
    call = LLMFunctionCall(
        call_id="call-abc-123",
        name="get_weather",
        arguments='{"city": "深圳"}',
    )
    executor = ToolExecutor(make_register())

    result = await executor.execute(call, context=TEST_CONTEXT)

    assert result.call_id == call.call_id
    assert result.kind == "tool_result"


@pytest.mark.parametrize(
    "user_id", [str(TEST_CONTEXT.user_id), TEST_CONTEXT.user_id.int, None],
    ids=["uuid_string", "uuid_integer", "none"],
)
def test_execution_context_requires_uuid_instance(user_id):
    with pytest.raises(TypeError, match=r"ExecutionContext\.user_id must be a UUID"):
        ExecutionContext(user_id=user_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("entry_point", ["invoke", "execute"])
@pytest.mark.parametrize("invalid_context", [None, {"user_id": TEST_CONTEXT.user_id}], ids=["none", "mapping"])
async def test_executor_entry_points_reject_invalid_context(entry_point, invalid_context):
    calls: list[object] = []

    async def record_handler(**kwargs: object) -> object:
        calls.append(kwargs)
        return "should not run"

    executor = ToolExecutor(make_register(record_handler))
    execute_tool = getattr(executor, entry_point)

    with pytest.raises(TypeError, match="context must be an ExecutionContext"):
        await execute_tool(make_weather_call(), context=invalid_context)

    assert calls == []
