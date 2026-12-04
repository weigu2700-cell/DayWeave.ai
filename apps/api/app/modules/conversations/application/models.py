
from dataclasses import dataclass, field
from uuid import UUID, uuid4


@dataclass
class BeginRunResult:

    conversation_id: UUID = field(default_factory=uuid4)
    user_id: UUID = field(default_factory=uuid4)
    run_id: UUID = field(default_factory=uuid4)
    user_message_id: UUID = field(default_factory=uuid4)
    assistant_message_id: UUID = field(default_factory=uuid4)