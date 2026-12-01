import inspect
import json
from contextlib import asynccontextmanager

import httpx2 as httpx
import pytest

from openai._models import construct_type
from openai import (
    AsyncOpenAI,
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)
from pydantic import ValidationError
from openai.types.responses import (
    Response,
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseReasoningItem,
)

from app.agent.gateway.errors import (
    LLMErrorCode,
    LLMGatewayError,
)
from app.agent.gateway.providers.openai_responses import (
    OpenAICompatibleGateway,
)
from app.agent.protocol import (
    LLMFunctionCall,
    LLMReplayItem,
    LLMRequest,
    LLMResponse,
    LLMToolDefinition,
    LLMToolResult,
)


def make_client(handler) -> AsyncOpenAI:
    transport = httpx.MockTransport(handler)

    http_client = httpx.AsyncClient(
        transport=transport,
        trust_env=False,
    )

    return AsyncOpenAI(
        api_key="test-key",
        base_url="https://example.invalid/v1",
        http_client=http_client,
        max_retries=0,
    )


@asynccontextmanager
async def make_gateway(handler):
    async with make_client(handler) as client:
        yield OpenAICompatibleGateway(
            ai_client=client,
            model="qwen3.8-flash",
        )


def make_response_payload() -> dict:
    return {
        "id": "resp_test_001",
        "object": "response",
        "created_at": 1700000000,
        "model": "qwen3.8-flash",
        "status": "completed",
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "output": [
            {
                "id": "msg_test_001",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {
                        "type": "output_text",
                        "text": "你好，我是有谱助手。",
                        "annotations": [],
                    }
                ],
            }
        ],
        "usage": {
            "input_tokens": 100,
            "output_tokens": 50,
            "total_tokens": 150,
            "input_tokens_details": {
                "cached_tokens": 0,
            },
            "output_tokens_details": {
                "reasoning_tokens": 0,
            },
        },
    }


def make_error_payload(status_code: int) -> dict:
    return {
        "error": {
            "message": f"simulated http {status_code}",
            "type": "invalid_request_error",
            "param": None,
            "code": None,
        }
    }


# ---------------------------------------------------------------------------
# 核心正常路径
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_success():
    """响应文本/元数据、TokenUsage、HTTP 路径与参数、store=False 一次性覆盖。"""
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(
            status_code=200,
            json=make_response_payload(),
        )

    async with make_gateway(handler) as gateway:
        response = await gateway.generate(
            LLMRequest(
                input_text="你好",
                instructions="你是有谱助手",
                max_output_tokens=512,
            )
        )

    assert isinstance(response, LLMResponse)

    # 响应文本与元数据转换
    assert response.response_id == "resp_test_001"
    assert response.status == "completed"
    assert response.model == "qwen3.8-flash"
    assert response.text == "你好，我是有谱助手。"

    # TokenUsage 转换
    assert response.usage is not None
    assert response.usage.input_tokens == 100
    assert response.usage.output_tokens == 50
    assert response.usage.total_tokens == 150

    # HTTP 请求路径与参数
    assert len(captured_requests) == 1
    sent_request = captured_requests[0]
    body = json.loads(sent_request.content)

    assert sent_request.method == "POST"
    assert sent_request.url.path == "/v1/responses"
    assert body["model"] == "qwen3.8-flash"
    assert body["input"] == "你好"
    assert body["instructions"] == "你是有谱助手"
    assert body["max_output_tokens"] == 512
    assert body["store"] is False


@pytest.mark.asyncio
async def test_generate_store_false():
    """隐私配置：请求必须显式关闭服务端存储。"""
    captured_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content))
        return httpx.Response(status_code=200, json=make_response_payload())

    async with make_gateway(handler) as gateway:
        await gateway.generate(LLMRequest(input_text="你好"))

    assert captured_bodies[0]["store"] is False


@pytest.mark.asyncio
async def test_generate_usage_none():
    """响应不含 usage 时，DTO 的 usage 字段应保持 None。"""
    payload = make_response_payload()
    payload["usage"] = None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    async with make_gateway(handler) as gateway:
        response = await gateway.generate(LLMRequest(input_text="你好"))

    assert isinstance(response, LLMResponse)
    assert response.usage is None
    assert response.text == "你好，我是有谱助手。"


# ---------------------------------------------------------------------------
# 异常转换
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            "simulated timeout",
            request=request,
        )

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(
                LLMRequest(input_text="你好")
            )

    assert exc_info.value.code == LLMErrorCode.TIMEOUT
    assert isinstance(
        exc_info.value.__cause__,
        APITimeoutError,
    )


@pytest.mark.asyncio
async def test_generate_connection_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "simulated connection error",
            request=request,
        )

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(
                LLMRequest(input_text="你好")
            )

    assert exc_info.value.code == LLMErrorCode.CONNECTION_ERROR
    assert isinstance(
        exc_info.value.__cause__,
        APIConnectionError,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected_code", "expected_cause"),
    [
        (401, LLMErrorCode.AUTHENTICATION_ERROR, AuthenticationError),
        (429, LLMErrorCode.RATE_LIMIT, RateLimitError),
        (400, LLMErrorCode.REQUEST_REJECTED, BadRequestError),
        (500, LLMErrorCode.PROVIDER_ERROR, InternalServerError),
    ],
)
async def test_generate_http_status_errors(
    status_code: int,
    expected_code: LLMErrorCode,
    expected_cause: type[Exception],
):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=status_code,
            json=make_error_payload(status_code),
        )

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(
                LLMRequest(input_text="你好")
            )

    assert exc_info.value.code == expected_code
    assert exc_info.value.status_code == status_code
    assert isinstance(
        exc_info.value.__cause__,
        expected_cause,
    )


@pytest.mark.asyncio
async def test_generate_invalid_response():
    """SDK 能解析，但内部 DTO 校验失败（负的 token 计数）。"""
    payload = make_response_payload()
    payload["usage"]["input_tokens"] = -1

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(
                LLMRequest(input_text="你好")
            )

    assert exc_info.value.code == LLMErrorCode.INVALID_RESPONSE
    assert isinstance(
        exc_info.value.__cause__,
        ValidationError,
    )


@pytest.mark.asyncio
async def test_generate_api_response_validation_error():
    """响应缺少必需字段，SDK 解析阶段即失败。"""
    payload = make_response_payload()
    del payload["id"]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(
                LLMRequest(input_text="你好")
            )

    assert exc_info.value.code == LLMErrorCode.INVALID_RESPONSE


# ---------------------------------------------------------------------------
# 数据协议
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("max_output_tokens", [0, -1])
def test_llm_request_invalid_tokens(max_output_tokens: int):
    with pytest.raises(ValidationError):
        LLMRequest(
            input_text="你好",
            max_output_tokens=max_output_tokens,
        )


def test_llm_request_extra_fields_rejected():
    with pytest.raises(ValidationError):
        LLMRequest(
            input_text="你好",
            unexpected_field="not allowed",
        )


# ---------------------------------------------------------------------------
# 上下文 Mapper：协议映射、分发与历史重建
# ---------------------------------------------------------------------------


def test_map_function_call_input():
    item = LLMFunctionCall(
        call_id="call_1",
        name="get_weather",
        arguments='{"city": "深圳"}',
        status="completed",
    )

    assert OpenAICompatibleGateway.map_function_call_input(item) == {
        "type": "function_call",
        "call_id": "call_1",
        "name": "get_weather",
        "arguments": '{"city": "深圳"}',
    }


def test_map_tool_result_input():
    item = LLMToolResult(call_id="call_1", output="晴")

    assert OpenAICompatibleGateway.map_tool_result_input(item) == {
        "type": "function_call_output",
        "call_id": "call_1",
        "output": "晴",
    }


@pytest.mark.parametrize("replay_type", ["reasoning", "message"])
def test_map_replay_input_passes_payload_through(replay_type: str):
    payload = {"type": replay_type, "role": "assistant", "content": []}
    item = LLMReplayItem(payload=payload)

    result = OpenAICompatibleGateway.map_replay_input(item)

    assert result == payload
    assert result is item.payload


def test_map_replay_input_rejects_unknown_payload_type():
    item = LLMReplayItem(payload={"type": "unknown"})

    with pytest.raises(ValueError, match="不支持的历史输出类型"):
        OpenAICompatibleGateway.map_replay_input(item)


def test_map_replay_input_rejects_foreign_provider_format():
    # Literal 字段已限制常规构造，这里绕过校验以覆盖运行时分支。
    item = LLMReplayItem.model_construct(
        provider_format="other_provider",
        payload={"type": "message"},
    )

    with pytest.raises(ValueError, match="不支持的回放数据格式"):
        OpenAICompatibleGateway.map_replay_input(item)


def test_map_context_item_dispatches_to_replay_mapper(monkeypatch):
    item = LLMReplayItem(payload={"type": "message"})
    called: list[LLMReplayItem] = []

    def fake_map(replay_item: LLMReplayItem) -> dict:
        called.append(replay_item)
        return {"type": "message"}

    monkeypatch.setattr(
        OpenAICompatibleGateway,
        "map_replay_input",
        staticmethod(fake_map),
    )

    result = OpenAICompatibleGateway.map_context_item(item)

    assert called == [item]
    assert result == {"type": "message"}


def test_map_context_item_dispatches_all_three_types():
    function_call = LLMFunctionCall(
        call_id="c1", name="f", arguments="{}"
    )
    tool_result = LLMToolResult(call_id="c1", output="ok")
    replay = LLMReplayItem(payload={"type": "reasoning"})

    assert OpenAICompatibleGateway.map_context_item(function_call) == {
        "type": "function_call",
        "call_id": "c1",
        "name": "f",
        "arguments": "{}",
    }
    assert OpenAICompatibleGateway.map_context_item(tool_result) == {
        "type": "function_call_output",
        "call_id": "c1",
        "output": "ok",
    }
    assert OpenAICompatibleGateway.map_context_item(replay) == {
        "type": "reasoning",
    }


def test_map_context_item_rejects_unsupported_type():
    with pytest.raises(TypeError, match="不支持的上下文对象"):
        OpenAICompatibleGateway.map_context_item(object())


def test_map_history_empty():
    assert OpenAICompatibleGateway.map_history([]) == []


def test_map_history_preserves_order():
    items = [
        LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
        LLMToolResult(call_id="c1", output="ok"),
        LLMReplayItem(payload={"type": "message"}),
        LLMReplayItem(payload={"type": "reasoning"}),
    ]

    result = OpenAICompatibleGateway.map_history(items)

    assert [item["type"] for item in result] == [
        "function_call",
        "function_call_output",
        "message",
        "reasoning",
    ]


@pytest.mark.parametrize(
    "method_name",
    [
        "map_function_call_input",
        "map_tool_result_input",
        "map_replay_input",
        "map_context_item",
        "map_history",
    ],
)
def test_mappers_are_staticmethods(method_name: str):
    raw = inspect.getattr_static(OpenAICompatibleGateway, method_name)

    assert isinstance(raw, staticmethod)


def test_build_input_maps_full_history():
    request = LLMRequest(
        input_text="继续",
        history=[
            LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
            LLMToolResult(call_id="c1", output="ok"),
            LLMReplayItem(
                payload={
                    "type": "message",
                    "role": "assistant",
                    "content": [],
                }
            ),
        ],
    )

    assert OpenAICompatibleGateway._build_input(request) == [
        {"role": "user", "content": "继续"},
        {
            "type": "function_call",
            "call_id": "c1",
            "name": "f",
            "arguments": "{}",
        },
        {
            "type": "function_call_output",
            "call_id": "c1",
            "output": "ok",
        },
        {"type": "message", "role": "assistant", "content": []},
    ]


# ---------------------------------------------------------------------------
# V2：输出项与响应组装
# ---------------------------------------------------------------------------


def make_mixed_output_payload() -> list[dict]:
    return [
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [
                {
                    "type": "output_text",
                    "text": "你好，我是有谱助手。",
                    "annotations": [],
                }
            ],
        },
        {
            "id": "rs_1",
            "type": "reasoning",
            "summary": [],
        },
        {
            "id": "fc_1",
            "type": "function_call",
            "call_id": "c1",
            "name": "get_weather",
            "arguments": '{"city":"深圳"}',
            "status": "completed",
        },
    ]


def make_mixed_response_payload() -> dict:
    payload = make_response_payload()
    payload["output"] = make_mixed_output_payload()
    return payload


def make_output_items():
    return [
        construct_type(
            value=make_mixed_output_payload()[0],
            type_=ResponseOutputMessage,
        ),
        ResponseReasoningItem(id="rs_1", summary=[], type="reasoning"),
        ResponseFunctionToolCall(
            id="fc_1",
            call_id="c1",
            name="get_weather",
            arguments='{"city":"深圳"}',
            type="function_call",
            status="completed",
        ),
    ]


def test_map_function_call():
    item = OpenAICompatibleGateway.map_function_call(make_output_items()[2])

    assert isinstance(item, LLMFunctionCall)
    assert item.call_id == "c1"
    assert item.name == "get_weather"
    assert item.arguments == '{"city":"深圳"}'
    assert item.status == "completed"


def test_map_replay_item():
    item = OpenAICompatibleGateway.map_replay_item(make_output_items()[1])

    assert isinstance(item, LLMReplayItem)
    assert item.provider_format == "openai_responses"
    assert item.payload["type"] == "reasoning"
    assert item.payload["id"] == "rs_1"


def test_map_output_item_dispatches_all_types():
    result = [
        OpenAICompatibleGateway.map_output_item(item)
        for item in make_output_items()
    ]

    assert isinstance(result[0], LLMReplayItem)
    assert result[0].payload["type"] == "message"
    assert isinstance(result[1], LLMReplayItem)
    assert result[1].payload["type"] == "reasoning"
    assert isinstance(result[2], LLMFunctionCall)


def test_map_output_item_rejects_unsupported_type():
    with pytest.raises(LLMGatewayError) as exc_info:
        OpenAICompatibleGateway.map_output_item(object())

    assert exc_info.value.code == LLMErrorCode.INVALID_RESPONSE


def test_map_output_items_preserves_order():
    assert OpenAICompatibleGateway.map_output_items([]) == []

    result = OpenAICompatibleGateway.map_output_items(make_output_items())

    assert [item.kind for item in result] == [
        "replay",
        "replay",
        "function_call",
    ]


def test_map_response():
    response = construct_type(
        value=make_mixed_response_payload(),
        type_=Response,
    )

    result = OpenAICompatibleGateway.map_response(response)

    assert isinstance(result, LLMResponse)
    assert result.response_id == "resp_test_001"
    assert result.model == "qwen3.8-flash"
    assert result.status == "completed"
    assert result.text == "你好，我是有谱助手。"
    assert result.usage is not None
    assert result.usage.input_tokens == 100
    assert [item.kind for item in result.output_items] == [
        "replay",
        "replay",
        "function_call",
    ]
    assert [call.call_id for call in result.function_calls] == ["c1"]


def test_map_response_usage_none():
    payload = make_mixed_response_payload()
    payload["usage"] = None
    response = construct_type(value=payload, type_=Response)

    result = OpenAICompatibleGateway.map_response(response)

    assert result.usage is None
    assert len(result.output_items) == 3


# ---------------------------------------------------------------------------
# V2：generate 集成
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_builds_tools_and_history():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(
            status_code=200,
            json=make_response_payload(),
        )

    async with make_gateway(handler) as gateway:
        await gateway.generate(
            LLMRequest(
                input_text="继续",
                tools=[
                    LLMToolDefinition(
                        name="get_weather",
                        description="查询天气",
                        parameters={"type": "object", "properties": {}},
                    )
                ],
                history=[
                    LLMFunctionCall(
                        call_id="c1", name="f", arguments="{}"
                    ),
                    LLMToolResult(call_id="c1", output="ok"),
                ],
            )
        )

    body = captured[0]
    assert body["tools"] == [
        {
            "type": "function",
            "name": "get_weather",
            "description": "查询天气",
            "parameters": {"type": "object", "properties": {}},
        }
    ]
    assert body["tool_choice"] == "auto"
    assert body["parallel_tool_calls"] is False
    assert body["input"] == [
        {"role": "user", "content": "继续"},
        {
            "type": "function_call",
            "call_id": "c1",
            "name": "f",
            "arguments": "{}",
        },
        {"type": "function_call_output", "call_id": "c1", "output": "ok"},
    ]


@pytest.mark.asyncio
async def test_generate_maps_function_call_output():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json=make_mixed_response_payload(),
        )

    async with make_gateway(handler) as gateway:
        response = await gateway.generate(LLMRequest(input_text="你好"))

    assert [item.kind for item in response.output_items] == [
        "replay",
        "replay",
        "function_call",
    ]
    assert [call.call_id for call in response.function_calls] == ["c1"]
    assert response.text == "你好，我是有谱助手。"


@pytest.mark.asyncio
async def test_generate_rejects_unsupported_output_type():
    payload = make_response_payload()
    payload["output"] = [
        {
            "id": "fs_1",
            "type": "file_search_call",
            "status": "completed",
            "queries": ["天气"],
        }
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(LLMRequest(input_text="你好"))

    assert exc_info.value.code == LLMErrorCode.INVALID_RESPONSE


# ---------------------------------------------------------------------------
# Gateway V2 测试计划（与验收清单 8 项一一对应）
# ---------------------------------------------------------------------------


def make_output_payload(output: list[dict]) -> dict:
    payload = make_response_payload()
    payload["output"] = output
    return payload


def make_function_call_payload(
        call_id: str,
        name: str,
        arguments: str,
) -> dict:
    return {
        "id": f"fc_{call_id}",
        "type": "function_call",
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "status": "completed",
    }


async def generate_with_payload(
        payload: dict,
        request: LLMRequest | None = None,
) -> LLMResponse:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    async with make_gateway(handler) as gateway:
        return await gateway.generate(
            request if request is not None else LLMRequest(input_text="你好")
        )


# 1. 普通文本生成兼容性
@pytest.mark.asyncio
async def test_v2_01_plain_text_generation_compatibility():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(status_code=200, json=make_response_payload())

    async with make_gateway(handler) as gateway:
        result = await gateway.generate(LLMRequest(input_text="你好"))

    assert result.text == "你好，我是有谱助手。"
    assert result.response_id == "resp_test_001"
    assert [item.kind for item in result.output_items] == ["replay"]
    assert captured[0]["input"] == "你好"
    assert "tools" not in captured[0]


# 2. 单工具调用响应映射
@pytest.mark.asyncio
async def test_v2_02_single_function_call_response_mapping():
    result = await generate_with_payload(
        make_output_payload(
            [make_function_call_payload("c1", "get_weather", '{"city":"深圳"}')]
        )
    )

    assert result.text == ""
    assert len(result.output_items) == 1
    call = result.output_items[0]
    assert isinstance(call, LLMFunctionCall)
    assert call.call_id == "c1"
    assert call.name == "get_weather"
    assert call.arguments == '{"city":"深圳"}'
    assert result.function_calls == [call]


# 3. 多工具调用响应映射
@pytest.mark.asyncio
async def test_v2_03_multiple_function_call_response_mapping():
    result = await generate_with_payload(
        make_output_payload(
            [
                make_function_call_payload("c1", "f", "{}"),
                make_function_call_payload("c2", "g", '{"x":1}'),
            ]
        )
    )

    assert [call.call_id for call in result.function_calls] == ["c1", "c2"]
    assert [call.name for call in result.function_calls] == ["f", "g"]
    assert [call.arguments for call in result.function_calls] == [
        "{}",
        '{"x":1}',
    ]
    assert [item.kind for item in result.output_items] == [
        "function_call",
        "function_call",
    ]


# 4. 请求历史与工具结果回传
@pytest.mark.asyncio
async def test_v2_04_history_and_tool_result_round_trip():
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(status_code=200, json=make_response_payload())

    async with make_gateway(handler) as gateway:
        await gateway.generate(
            LLMRequest(
                input_text="继续",
                tools=[
                    LLMToolDefinition(
                        name="get_weather",
                        description="查询天气",
                        parameters={"type": "object"},
                    )
                ],
                history=[
                    LLMFunctionCall(call_id="c1", name="f", arguments="{}"),
                    LLMToolResult(call_id="c1", output="晴"),
                ],
            )
        )

    assert captured[0]["input"] == [
        {"role": "user", "content": "继续"},
        {
            "type": "function_call",
            "call_id": "c1",
            "name": "f",
            "arguments": "{}",
        },
        {"type": "function_call_output", "call_id": "c1", "output": "晴"},
    ]


# 5. Reasoning 与 Message 往返转换
@pytest.mark.asyncio
async def test_v2_05_reasoning_and_message_round_trip():
    response = construct_type(
        value=make_mixed_response_payload(),
        type_=Response,
    )
    mapped = OpenAICompatibleGateway.map_response(response)
    replays = [
        item
        for item in mapped.output_items
        if isinstance(item, LLMReplayItem)
    ]

    assert [item.payload["type"] for item in replays] == [
        "message",
        "reasoning",
    ]

    rebuilt = OpenAICompatibleGateway._build_input(
        LLMRequest(input_text="继续", history=replays)
    )

    assert rebuilt[1:] == [item.payload for item in replays]


# 6. usage 为空及正常统计
@pytest.mark.asyncio
@pytest.mark.parametrize("usage", [None, "full"])
async def test_v2_06_usage_none_and_normal(usage: str | None):
    payload = make_response_payload()
    if usage is None:
        payload["usage"] = None

    result = await generate_with_payload(payload)

    if usage is None:
        assert result.usage is None
    else:
        assert result.usage is not None
        assert result.usage.input_tokens == 100
        assert result.usage.output_tokens == 50
        assert result.usage.total_tokens == 150


# 7. 不支持的输出类型
@pytest.mark.asyncio
async def test_v2_07_unsupported_output_type():
    payload = make_output_payload(
        [
            {
                "id": "fs_1",
                "type": "file_search_call",
                "status": "completed",
                "queries": ["天气"],
            }
        ]
    )

    with pytest.raises(LLMGatewayError) as exc_info:
        await generate_with_payload(payload)

    assert exc_info.value.code == LLMErrorCode.INVALID_RESPONSE


# 8. V1 异常转换回归测试
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "expected_code", "expected_cause"),
    [
        ("timeout", LLMErrorCode.TIMEOUT, APITimeoutError),
        ("connection", LLMErrorCode.CONNECTION_ERROR, APIConnectionError),
        ("auth", LLMErrorCode.AUTHENTICATION_ERROR, AuthenticationError),
        ("rate_limit", LLMErrorCode.RATE_LIMIT, RateLimitError),
        ("bad_request", LLMErrorCode.REQUEST_REJECTED, BadRequestError),
        ("server", LLMErrorCode.PROVIDER_ERROR, InternalServerError),
        ("invalid_dto", LLMErrorCode.INVALID_RESPONSE, ValidationError),
        ("sdk_validation", LLMErrorCode.INVALID_RESPONSE, None),
    ],
)
async def test_v2_08_v1_exception_conversion_regression(
        kind: str,
        expected_code: LLMErrorCode,
        expected_cause: type[Exception] | None,
):
    status_by_kind = {
        "auth": 401,
        "rate_limit": 429,
        "bad_request": 400,
        "server": 500,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if kind == "timeout":
            raise httpx.ReadTimeout("simulated timeout", request=request)
        if kind == "connection":
            raise httpx.ConnectError(
                "simulated connection error", request=request
            )

        payload = make_response_payload()
        if kind == "invalid_dto":
            payload["usage"]["input_tokens"] = -1
            return httpx.Response(status_code=200, json=payload)
        if kind == "sdk_validation":
            del payload["id"]
            return httpx.Response(status_code=200, json=payload)

        status = status_by_kind[kind]
        return httpx.Response(
            status_code=status,
            json=make_error_payload(status),
        )

    async with make_gateway(handler) as gateway:
        with pytest.raises(LLMGatewayError) as exc_info:
            await gateway.generate(LLMRequest(input_text="你好"))

    assert exc_info.value.code == expected_code
    if expected_cause is not None:
        assert isinstance(exc_info.value.__cause__, expected_cause)
