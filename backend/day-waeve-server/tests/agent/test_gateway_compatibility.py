"""从 test_gateway.py 拆分的测试：共享夹具见 _test_gateway_harness.py。"""

from tests.agent._test_gateway_harness import *  # noqa: F401,F403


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
