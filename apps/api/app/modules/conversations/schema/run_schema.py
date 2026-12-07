from pydantic import ConfigDict, field_validator

from app.modules.assistant.schema.schemas import AgentRunRequest


class ConversationRunRequest(AgentRunRequest):
    """会话运行只接受用户输入和排程窗口。"""

    model_config = ConfigDict(extra="forbid")

    @field_validator("message")
    @classmethod
    def reject_blank_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("消息不能全为空白")
        return value
