"""从 test_gateway.py 拆分的测试：共享夹具见 _test_gateway_harness.py。"""

from tests.agent._test_gateway_harness import *  # noqa: F401,F403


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
