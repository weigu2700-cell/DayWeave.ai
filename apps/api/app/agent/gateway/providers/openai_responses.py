from app.modules.assistant.application.context_builder import build_conversation_history
from openai import (
    APIError,
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
    APIResponseValidationError,
    AuthenticationError,
    RateLimitError,
    InternalServerError,
)

from pydantic import ValidationError

from app.agent.gateway.errors import (
    LLMErrorCode,
    LLMGatewayError,
)
from app.agent.gateway.protocol import LLMGateway
from typing import cast

from openai import AsyncOpenAI, omit
from openai.types.responses import (
    Response,
    ResponseInputParam,
    ResponseInputItemParam,
    ResponseOutputItem,
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseReasoningItem,
    ToolParam,
)

from app.agent.protocol import (
    LLMRequest,
    LLMResponse,
    LLMToolDefinition,
    LLMFunctionCall,
    LLMToolResult,
    LLMReplayItem,
    LLMContextItem,
    LLMOutputItem,
    TokenUsage, LLMMessage,
)

class OpenAICompatibleGateway(LLMGateway):
    def __init__(self, ai_client:AsyncOpenAI, model:str):
        self._ai_client = ai_client
        self._model = model

    async def generate(
            self,
            request: LLMRequest,
    ) -> LLMResponse:

        inputs = self._build_input(request)
        tools = self.map_tools(request.tools)

        try:
            response = await self._ai_client.responses.create(
                model=self._model,
                input=inputs,
                instructions=request.instructions,
                max_output_tokens=request.max_output_tokens,
                tools=tools if tools else omit,
                tool_choice=request.tool_choice if tools else omit,
                parallel_tool_calls=(
                    request.parallel_tool_calls
                    if tools
                    else omit
                ),
                store=False,
            )

        except APITimeoutError as exc:
            raise LLMGatewayError(
                LLMErrorCode.TIMEOUT,
                "模型调用超时",
            ) from exc

        except APIConnectionError as exc:
            raise LLMGatewayError(
                LLMErrorCode.CONNECTION_ERROR,
                "无法连接模型服务",
            ) from exc

        except AuthenticationError as exc:
            raise LLMGatewayError(
                LLMErrorCode.AUTHENTICATION_ERROR,
                "模型服务认证失败",
                status_code=exc.status_code,
            ) from exc

        except RateLimitError as exc:
            raise LLMGatewayError(
                LLMErrorCode.RATE_LIMIT,
                "模型服务请求受限",
                status_code=exc.status_code,
            ) from exc

        except InternalServerError as exc:
            raise LLMGatewayError(
                LLMErrorCode.PROVIDER_ERROR,
                "模型供应商服务异常",
                status_code=exc.status_code,
            ) from exc

        except APIStatusError as exc:
            raise LLMGatewayError(
                LLMErrorCode.REQUEST_REJECTED,
                "模型请求被拒绝",
                status_code=exc.status_code,
            ) from exc

        except APIResponseValidationError as exc:
            raise LLMGatewayError(
                LLMErrorCode.INVALID_RESPONSE,
                "模型响应校验失败",
            ) from exc

        except APIError as exc:
            raise LLMGatewayError(
                LLMErrorCode.PROVIDER_ERROR,
                "模型服务调用失败",
            ) from exc

        try:
            return self.map_response(response)

        except ValidationError as exc:
            raise LLMGatewayError(
                LLMErrorCode.INVALID_RESPONSE,
                "模型响应不符合内部数据协议",
            ) from exc


    @staticmethod
    def map_function_call_input(
            item: LLMFunctionCall,
    ) -> ResponseInputItemParam:
        return {
            "type": "function_call",
            "call_id": item.call_id,
            "name": item.name,
            "arguments": item.arguments,
        }

    @staticmethod
    def map_tool_result_input(
            item: LLMToolResult,
    ) -> ResponseInputItemParam:
        return {
            "type": "function_call_output",
            "call_id": item.call_id,
            "output": item.output,
        }

    @staticmethod
    def map_replay_input(
            item: LLMReplayItem,
    ) -> ResponseInputItemParam:
        if item.provider_format != "openai_responses":
            raise ValueError("不支持的回放数据格式")

        if item.payload.get("type") not in (
                "reasoning",
                "message",
        ):
            raise ValueError("不支持的历史输出类型")

        return cast(ResponseInputItemParam, item.payload)

    @staticmethod
    def map_context_item(
            item: LLMContextItem,
    ) -> ResponseInputItemParam:
        if isinstance(item, LLMFunctionCall):
            return OpenAICompatibleGateway.map_function_call_input(item)

        if isinstance(item, LLMToolResult):
            return OpenAICompatibleGateway.map_tool_result_input(item)

        if isinstance(item, LLMReplayItem):
            return OpenAICompatibleGateway.map_replay_input(item)

        raise TypeError("不支持的上下文对象")

    @staticmethod
    def map_history(
            history: list[LLMContextItem],
    ) -> list[ResponseInputItemParam]:
        return [
            OpenAICompatibleGateway.map_context_item(item)
            for item in history
        ]

    @staticmethod
    def map_function_call(
            item: ResponseFunctionToolCall,
    ) -> LLMFunctionCall:
        return LLMFunctionCall(
            call_id=item.call_id,
            name=item.name,
            arguments=item.arguments,
            status=item.status,
        )

    @staticmethod
    def map_replay_item(
            item: ResponseOutputItem,
    ) -> LLMReplayItem:
        return LLMReplayItem(
            provider_format="openai_responses",
            payload=item.model_dump(
                mode="json",
                exclude_none=True,
            ),
        )

    @staticmethod
    def map_output_item(
            item: ResponseOutputItem,
    ) -> LLMOutputItem:
        if isinstance(item, ResponseFunctionToolCall):
            return OpenAICompatibleGateway.map_function_call(item)

        if isinstance(item, (ResponseOutputMessage, ResponseReasoningItem)):
            return OpenAICompatibleGateway.map_replay_item(item)

        raise LLMGatewayError(
            LLMErrorCode.INVALID_RESPONSE,
            "模型返回了暂不支持的输出类型",
        )

    @staticmethod
    def map_output_items(
            items: list[ResponseOutputItem],
    ) -> list[LLMOutputItem]:
        return [
            OpenAICompatibleGateway.map_output_item(item)
            for item in items
        ]

    @staticmethod
    def map_tools(
            definitions: list[LLMToolDefinition],
    ) -> list[ToolParam]:

        return [
            cast(
                ToolParam,
                {
                    "type": "function",
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            )
            for tool in definitions
        ]

    @staticmethod
    def _build_input(
            request: LLMRequest,
    ) -> str | ResponseInputParam:



        if not request.history and not request.tools and not request.conversation_history:
            return request.input_text

        inputs: ResponseInputParam = [
            OpenAICompatibleGateway.map_conversation_message(llm_message_history)
            for llm_message_history in request.conversation_history
        ]

        inputs.append(
            {
                "role": "user",
                "content": request.input_text,
            }
        )


        inputs.extend(
            OpenAICompatibleGateway.map_history(request.history)
        )

        return inputs

    @staticmethod
    def map_response(
            response: Response,
    ) -> LLMResponse:
        usage = (
            TokenUsage.model_validate(
                response.usage,
                from_attributes=True,
            )
            if response.usage is not None
            else None
        )

        return LLMResponse(
            response_id=response.id,
            model=response.model,
            status=response.status,
            text=response.output_text,
            usage=usage,
            output_items=OpenAICompatibleGateway.map_output_items(
                response.output
            ),
        )

    @staticmethod
    def map_conversation_message(
            message: LLMMessage,
    ) -> ResponseInputItemParam:
        return {
            "role": message.role,
            "content": message.content
        }
