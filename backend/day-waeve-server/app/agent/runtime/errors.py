from app.agent.runtime.models import AgentStopReason
from app.agent.protocol import LLMResponse


class AgentRoundBudgetExceededError(RuntimeError):
    def __init__(self, code: AgentStopReason | None, message: str = "模型调用预算耗尽"):
        super().__init__(message)
        self.code = code
        self.message = message


class AgentModelNotCompletedError(RuntimeError):
    def __init__(self, code: AgentStopReason| None, message: str = "模型响应未正常完成"):
        super().__init__(message)
        self.code = code
        self.message = message


class AgentToolPrevalidationError(RuntimeError):
    def __init__(self, message: str, response: LLMResponse) -> None:
        super().__init__(message)
        self.response = response
