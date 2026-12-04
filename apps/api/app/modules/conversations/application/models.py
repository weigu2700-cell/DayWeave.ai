
from typing_extensions import Literal
from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class BeginRunResult:

    conversation_id: UUID
    user_id: UUID
    run_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID
    user_message_sequence: int


@dataclass
class FinishRunRequest:
    content: str | None = field(default_factory=str)
    run_status: str = field(default_factory=str)
    stop_reason: str = field(default_factory=str)
    business_state: Literal["not_attempted", "reported", "unknown" ] = "not_attempted"
    business_result: dict[str, object] | None = field(default_factory=dict)