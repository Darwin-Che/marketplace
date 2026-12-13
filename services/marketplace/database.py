"""PostgreSQL connection setup. Run `python -m database` to check connectivity."""

import asyncio
import os

from sqlalchemy import URL, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base for ORM models; declaring models does not create database tables."""


def database_url() -> URL:
    password = os.environ.get("PGPASSWORD")
    if not password:
        raise ValueError("PGPASSWORD must be set to connect to PostgreSQL.")

    try:
        port = int(os.environ.get("PGPORT", "5432"))
    except ValueError:
        raise ValueError("PGPORT must be an integer from 1 to 65535.") from None
    if not 1 <= port <= 65535:
        raise ValueError("PGPORT must be an integer from 1 to 65535.")

    # URL.create handles reserved characters in passwords without manual escaping.
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("PGUSER", "marketplace"),
        password=password,
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=port,
        database=os.environ.get("PGDATABASE", "marketplace"),
    )


def create_database_engine() -> AsyncEngine:
    return create_async_engine(
        database_url(),
        pool_pre_ping=True,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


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
