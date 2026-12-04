
import asyncio

from sqlalchemy import text

from app.infrastructure.database.session import engine


async def main():
    try:
        async with engine.connect() as conn:
            result = await conn.scalar(text("SELECT 1"))
            print(f"PostgreSQL connected: {result}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
