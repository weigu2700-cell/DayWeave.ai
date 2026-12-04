from dataclasses import dataclass
from uuid import UUID


def _validate_user_id(user_id: object) -> None:
    if not isinstance(user_id, UUID):
        raise TypeError("ExecutionContext.user_id must be a UUID")


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    user_id: UUID

    def __post_init__(self) -> None:
        _validate_user_id(self.user_id)


def require_execution_context(context: object) -> None:
    if not isinstance(context, ExecutionContext):
        raise TypeError("context must be an ExecutionContext")
    _validate_user_id(getattr(context, "user_id", None))
