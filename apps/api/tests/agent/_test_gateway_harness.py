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

