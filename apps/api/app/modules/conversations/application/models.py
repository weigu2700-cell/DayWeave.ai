
from typing_extensions import Literal
from dataclasses import dataclass, field
from uuid import UUID, uuid4


@dataclass
class BeginRunResult:

    conversation_id: UUID = field(default_factory=uuid4)
    user_id: UUID = field(default_factory=uuid4)
    run_id: UUID = field(default_factory=uuid4)
    user_message_id: UUID = field(default_factory=uuid4)
    assistant_message_id: UUID = field(default_factory=uuid4)
    user_message_sequence: int = field(default_factory=int)


@dataclass
class FinishRunRequest:
    content: str | None = field(default_factory=str)
    run_status: str = field(default_factory=str)
    stop_reason: str = field(default_factory=str)
    business_state: Literal["not_attempted", "reported", "unknown" ] = "not_attempted"
    business_result: dict[str, object] | None = field(default_factory=dict)