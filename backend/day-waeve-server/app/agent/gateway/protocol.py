from typing import Protocol

from app.agent.protocol import LLMRequest, LLMResponse


class LLMGateway(Protocol):
    async def generate(self, request: LLMRequest) -> LLMResponse:
        ...
