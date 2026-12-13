"""Check connectivity with `python -m app.db`."""

import asyncio

from sqlalchemy import select

from app.db.session import create_database_engine, create_session_factory


async def check_connection() -> int:
    engine = create_database_engine()
    try:
        sessions = create_session_factory(engine)
        async with sessions() as session:
            result = await session.scalar(select(1))
            if result != 1:
                raise RuntimeError("Unexpected PostgreSQL connection check result.")
            return result
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(check_connection())
    print("PostgreSQL connection OK (SELECT 1 = 1).")
