from typing import Protocol

from app.agent.context.execution_context import ExecutionContext
from app.agent.protocol import LLMFunctionCall, LLMToolResult
from app.agent.tools.spec import ToolSpec


class ToolExecution(Protocol):
    """Runtime 执行工具所需的接口。"""

    async def execute(
        self, call: LLMFunctionCall, context: ExecutionContext
    ) -> LLMToolResult:
        ...


class ToolLookup(Protocol):
    """执行器只需按名称查找已注册工具。"""

    def get_tool_by_name(self, tool_name: str) -> ToolSpec:
        ...
