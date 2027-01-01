import asyncio
from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401 - register all ORM tables with Base.metadata
from app.db.base import Base
from app.db.session import create_database_engine, database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    # These objects use native extension types, indexes and trigger-managed
    # SQL. Keep them under the explicit migrations that own their lifecycle.
    if type_ == "table" and name in {"listing_embeddings", "listing_embedding_jobs"}:
        return False
    if type_ == "index" and parent_names["table_name"] == "listings":
        return name != "ix_listings_bm25"
    return True


def run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online():
    engine = create_database_engine()
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    run_migrations(config.attributes["connection"])
else:
    asyncio.run(run_online())
