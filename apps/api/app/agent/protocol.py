from typing import Literal, Annotated, Union
from pydantic import BaseModel, ConfigDict, Field, JsonValue


class LLMRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_text: str = Field(min_length=1)
    instructions: str | None = None
    max_output_tokens: int = Field(default=1024, gt=0)

    tools: list[LLMToolDefinition] = Field(
        default_factory=list,
    )

    history: list[LLMContextItem] = Field(
        default_factory=list,
    )

    tool_choice: Literal["auto", "none"] = "auto"

    parallel_tool_calls: bool = False
    conversation_history: list[LLMMessage] = Field(default_factory=list)

class TokenUsage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)

class LLMResponse(BaseModel):
    response_id: str
    model: str
    status: str | None
    text: str
    usage: TokenUsage | None = None

    output_items: list[LLMOutputItem] = Field(
        default_factory=list,
    )

    @property
    def function_calls(self) -> list[LLMFunctionCall]:
        return [
            item
            for item in self.output_items
            if isinstance(item, LLMFunctionCall)
        ]

class LLMToolDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    parameters: dict[str, JsonValue]

class LLMFunctionCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["function_call"] = "function_call"

    call_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    arguments: str
    status: str | None = None

class LLMToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["tool_result"] = "tool_result"

    call_id: str = Field(min_length=1)
    output: str

class LLMReplayItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["replay"] = "replay"

    provider_format: Literal[
        "openai_responses"
    ] = "openai_responses"

    payload: dict[str, JsonValue] = Field(repr=False)


LLMOutputItem = Annotated[
    LLMFunctionCall | LLMReplayItem,
    Field(discriminator="kind"),
]

LLMContextItem = Annotated[
    LLMFunctionCall | LLMToolResult | LLMReplayItem,
    Field(discriminator="kind"),
]


class ToolStartEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["tool_start"] = "tool_start"

    call_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)

class RunCompletedEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["run_completed"] = "run_completed"

    run_id: str = Field(min_length=1)
    message: str = Field(min_length=1)

AgentEvent = Annotated[
    ToolStartEvent | RunCompletedEvent,
    Field(discriminator="kind"),
]

class LLMMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1)