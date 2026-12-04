from app.agent.context.execution_context import ExecutionContext, require_execution_context
from app.agent.tools.errors import (
    ToolArgumentsError,
    ToolException,
    ToolNotFoundError,
    ToolResourceNotFoundError,
    ToolWriteAlreadyAttemptedError,
)
import json

from pydantic import BaseModel, ValidationError
from app.agent.tools.spec import ToolSpec
from app.agent.protocol import LLMFunctionCall, LLMToolResult
from app.agent.tools.protocol import ToolExecution, ToolLookup




def construct_error(exc: ToolException) -> dict[str, object]:
    return {
        "ok": False,
        "error": {
            "code": exc.code.value,
            "message": exc.message,
        }
    }


class ToolExecutor(ToolExecution):
    def __init__(self, register: ToolLookup) -> None:
        self._register = register


    def prepare(self, call: LLMFunctionCall) -> tuple[ToolSpec, BaseModel]:

        try:
            spec = self._register.get_tool_by_name(call.name)
        except KeyError as exc:
            raise ToolNotFoundError(
                "工具未注册"
            ) from exc


        try:
            validated_args = spec.args_model.model_validate_json(
                call.arguments,
            )
        except ValidationError as exc:
            raise ToolArgumentsError(
                "工具参数不符合要求"
            ) from exc

        return spec, validated_args

    async def invoke(self, call: LLMFunctionCall, context: ExecutionContext) -> object:
        require_execution_context(context)
        spec, validated_args = self.prepare(call)
        handler_args = validated_args.model_dump(mode="python")
        if "context" in handler_args:
            raise ToolArgumentsError("工具参数不符合要求")

        return await spec.handler(**handler_args, context=context)

    async def execute(
            self,
            call: LLMFunctionCall,
            context: ExecutionContext,
    ) -> LLMToolResult:
        require_execution_context(context)

        try:
            result = await self.invoke(call, context)

        except (
            ToolNotFoundError,
            ToolArgumentsError,
            ToolResourceNotFoundError,
            ToolWriteAlreadyAttemptedError,
        ) as exc:
            payload = construct_error(exc)

        else:
            payload = {
                "ok": True,
                "data": result,
            }

        tool_output = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
        )

        return LLMToolResult(
            kind="tool_result",
            call_id=call.call_id,
            output=tool_output,
        )

