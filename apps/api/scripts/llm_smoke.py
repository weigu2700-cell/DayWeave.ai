from app.main import app
import asyncio

from app.agent.protocol import LLMRequest


async def main() -> None:
    request = LLMRequest(
        input_text="你好",
        instructions="你是有谱的 AI 助手",
    )

    # 网关在 FastAPI lifespan 中初始化并挂载到 app.state，这里需要显式进入该上下文
    async with app.router.lifespan_context(app):
        response = await app.state.llm_gateway.generate(request)
        print(response.model_dump_json(indent=2))

if __name__ == "__main__":
    asyncio.run(main())