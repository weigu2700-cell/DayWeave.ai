from enum import StrEnum


class ToolErrorCode(StrEnum):
    TOOL_NOT_FOUND = "tool_not_found"
    INVALID_ARGUMENTS = "invalid_arguments"
    RESOURCE_NOT_FOUND = "resource_not_found"
    WRITE_ALREADY_ATTEMPTED = "write_already_attempted"


class ToolException(Exception):
    def __init__(self, code: ToolErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ToolNotFoundError(ToolException):
    def __init__(self, message: str = "工具未注册") -> None:
        super().__init__(ToolErrorCode.TOOL_NOT_FOUND, message)


class ToolArgumentsError(ToolException):
    def __init__(self, message: str = "工具参数不符合要求") -> None:
        super().__init__(ToolErrorCode.INVALID_ARGUMENTS, message)


class ToolResourceNotFoundError(ToolException):
    def __init__(self, message: str) -> None:
        super().__init__(ToolErrorCode.RESOURCE_NOT_FOUND, message)


class ToolWriteAlreadyAttemptedError(ToolException):
    def __init__(self, message: str = "本次运行已经发起任务创建") -> None:
        super().__init__(ToolErrorCode.WRITE_ALREADY_ATTEMPTED, message)
