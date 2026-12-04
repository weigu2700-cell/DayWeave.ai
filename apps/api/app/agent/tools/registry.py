from pydantic import AliasChoices, AliasPath

from app.agent.protocol import LLMToolDefinition
from app.agent.tools.protocol import ToolLookup
from app.agent.tools.spec import ToolSpec


def _uses_reserved_context_alias(alias: str | AliasChoices | AliasPath | None) -> bool:
    if isinstance(alias, AliasChoices):
        return any(path[0] == "context" for path in alias.convert_to_aliases())
    if isinstance(alias, AliasPath):
        return alias.path[0] == "context"
    return alias == "context"


class ToolRegistry(ToolLookup):
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register_tool(self, tool: ToolSpec) -> None:
        is_registered = tool.name in self._tools
        if is_registered:
            raise ValueError(f"工具 {tool.name} 已经注册")
        fields = tool.args_model.model_fields
        if "context" in fields or any(
            _uses_reserved_context_alias(field.validation_alias) for field in fields.values()
        ):
            raise ValueError(f"工具 {tool.name} 的参数不能声明保留字段 context")
        self._tools[tool.name] = tool

    def get_tool_by_name(self, tool_name: str) -> ToolSpec:
        tool = self._tools.get(tool_name)
        if tool is None:
            raise KeyError("工具不存在")
        return tool

    def list_definitions(self) -> list[LLMToolDefinition]:
        return [
            tool.to_definition()
            for tool in self._tools.values()
        ]
