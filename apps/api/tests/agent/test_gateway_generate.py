"""从 test_gateway.py 拆分的测试：共享夹具见 _test_gateway_harness.py。"""

from tests.agent._test_gateway_harness import *  # noqa: F401,F403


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
