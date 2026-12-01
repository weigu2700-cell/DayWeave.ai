import pytest
from pydantic import AliasChoices, AliasPath, BaseModel, Field, create_model

from app.agent.protocol import LLMToolDefinition
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.spec import ToolSpec


class AddArgs(BaseModel):
    a: int
    b: int


class EchoArgs(BaseModel):
    text: str


async def noop_handler(**kwargs: object) -> object:
    return kwargs


def make_tool(
    name: str = "add",
    description: str = "两数相加",
    args_model: type[BaseModel] = AddArgs,
    handler=noop_handler,
) -> ToolSpec:
    return ToolSpec(
        name=name,
        description=description,
        args_model=args_model,
        handler=handler,
    )


# ---------------------------------------------------------------------------
# 注册与查询
# ---------------------------------------------------------------------------


def test_register_tool_success():
    """成功注册工具：注册后可按名称取回同一个 ToolSpec 实例。"""
    register = ToolRegistry()
    tool = make_tool()

    register.register_tool(tool)

    assert register.get_tool_by_name("add") is tool
    assert len(register.list_definitions()) == 1


def test_get_tool_by_name_returns_correct_spec():
    """根据名称获取正确的 ToolSpec：多个工具互不串扰。"""
    register = ToolRegistry()
    add_tool = make_tool("add", "两数相加", AddArgs)
    echo_tool = make_tool("echo", "回显文本", EchoArgs)
    register.register_tool(add_tool)
    register.register_tool(echo_tool)

    assert register.get_tool_by_name("add") is add_tool
    assert register.get_tool_by_name("echo") is echo_tool
    assert register.get_tool_by_name("add").args_model is AddArgs
    assert register.get_tool_by_name("echo").args_model is EchoArgs


def test_register_tool_rejects_duplicate():
    """拒绝重复注册：同名工具抛 ValueError，且原工具不被覆盖。"""
    register = ToolRegistry()
    original = make_tool("add", "两数相加")
    duplicate = make_tool("add", "另一个加法")
    register.register_tool(original)

    with pytest.raises(ValueError, match="工具 add 已经注册"):
        register.register_tool(duplicate)

    assert register.get_tool_by_name("add") is original
    definitions = register.list_definitions()
    assert len(definitions) == 1
    assert definitions[0].description == "两数相加"


@pytest.mark.parametrize("registered", [False, True])
def test_get_tool_by_name_raises_when_missing(registered: bool):
    """查询不存在的工具时抛 KeyError（空 Registry 与已注册工具两种情况）。"""
    register = ToolRegistry()
    if registered:
        register.register_tool(make_tool("add"))

    with pytest.raises(KeyError, match="工具不存在"):
        register.get_tool_by_name("missing")


# ---------------------------------------------------------------------------
# LLMToolDefinition 生成
# ---------------------------------------------------------------------------


def test_to_definition_uses_args_model_schema():
    """to_definition 用 args_model 的 JSON Schema 生成 LLMToolDefinition。"""
    tool = make_tool("add", "两数相加", AddArgs)

    definition = tool.to_definition()

    assert isinstance(definition, LLMToolDefinition)
    assert definition.name == "add"
    assert definition.description == "两数相加"
    assert definition.parameters == AddArgs.model_json_schema()
    assert definition.parameters["type"] == "object"
    assert set(definition.parameters["properties"]) == {"a", "b"}
    assert definition.parameters["required"] == ["a", "b"]


def test_list_definitions_builds_correct_definitions():
    """生成正确的 LLMToolDefinition 列表：名称、描述、参数与各工具一一对应。"""
    register = ToolRegistry()
    register.register_tool(make_tool("add", "两数相加", AddArgs))
    register.register_tool(make_tool("echo", "回显文本", EchoArgs))

    definitions = register.list_definitions()

    assert len(definitions) == 2
    assert all(
        isinstance(definition, LLMToolDefinition)
        for definition in definitions
    )
    by_name = {definition.name: definition for definition in definitions}
    assert by_name["add"].description == "两数相加"
    assert by_name["add"].parameters == AddArgs.model_json_schema()
    assert by_name["echo"].description == "回显文本"
    assert by_name["echo"].parameters == EchoArgs.model_json_schema()


def test_list_definitions_empty_registry():
    """空 Registry 返回空工具描述列表。"""
    assert ToolRegistry().list_definitions() == []


@pytest.mark.parametrize(
    "args_model",
    [
        pytest.param(create_model("DirectContext", context=(str, ...)), id="field"),
        pytest.param(create_model("ContextAlias", value=(str, Field(alias="context"))), id="alias"),
        pytest.param(
            create_model("ContextAliasChoice", value=(str, Field(validation_alias=AliasChoices("value", "context")))),
            id="alternate_alias",
        ),
        pytest.param(
            create_model("ContextAliasPath", value=(str, Field(validation_alias=AliasPath("context", "value")))),
            id="alias_path",
        ),
    ],
)
def test_register_tool_rejects_reserved_context_without_changing_registry(args_model):
    register = ToolRegistry()
    original = make_tool()
    register.register_tool(original)

    with pytest.raises(ValueError, match="保留字段 context"):
        register.register_tool(make_tool("conflicting", args_model=args_model))

    assert register.get_tool_by_name(original.name) is original
    with pytest.raises(KeyError):
        register.get_tool_by_name("conflicting")
    assert register.list_definitions() == [original.to_definition()]
