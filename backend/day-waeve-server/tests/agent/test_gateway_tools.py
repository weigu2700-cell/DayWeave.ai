"""从 test_gateway.py 拆分的测试：共享夹具见 _test_gateway_harness.py。"""

from tests.agent._test_gateway_harness import *  # noqa: F401,F403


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
