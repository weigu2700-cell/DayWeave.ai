from enum import StrEnum


class LLMErrorCode(StrEnum):
    TIMEOUT = "timeout"
    CONNECTION_ERROR = "connection_error"
    RATE_LIMIT = "rate_limit"
    AUTHENTICATION_ERROR = "authentication_error"
    REQUEST_REJECTED = "request_rejected"
    PROVIDER_ERROR = "provider_error"
    INVALID_RESPONSE = "invalid_response"



class LLMGatewayError(Exception):
    def __init__(self,code:LLMErrorCode,message:str,*,status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code