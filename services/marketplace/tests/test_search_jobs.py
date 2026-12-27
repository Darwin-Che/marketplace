import asyncio
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import search_jobs as jobs
from app.db.session import create_database_engine, database_url
from app.search_embeddings import DIMENSIONS, EmbeddingError
from test_migrations import run_command


class EmbeddingWorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_worker_does_not_poll(self):
        with (
            patch.object(jobs, "embeddings_enabled", return_value=False),
            patch.object(jobs, "run_worker") as worker,
        ):
            async with jobs.embedding_worker(MagicMock()):
                pass
            worker.assert_not_called()

    async def test_shutdown_cancels_and_awaits_worker(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def wait_for_stop(engine):
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()

        with (
            patch.object(jobs, "embeddings_enabled", return_value=True),
            patch.object(jobs, "run_worker", wait_for_stop),
        ):
            async with jobs.embedding_worker(MagicMock()):
                await asyncio.wait_for(started.wait(), timeout=2)
            self.assertTrue(stopped.is_set())

    async def test_no_write_when_revision_or_lease_was_lost(self):
        for checks in ([None], [1, None]):
            engine = MagicMock()
            conn = AsyncMock()
            engine.begin.return_value.__aenter__.return_value = conn
            conn.scalar.side_effect = checks
            job = {"title": "Desk", "description": None}
            with (
                patch.object(jobs, "claim_job", return_value=job),
                patch.object(jobs, "embed_listing", return_value=[1.0] * DIMENSIONS),
            ):
                self.assertTrue(await jobs.process_job(engine))
                self.assertEqual(conn.scalar.await_count, len(checks))
                conn.execute.assert_not_awaited()


@unittest.skipUnless(
    os.environ.get("RUN_DATABASE_TESTS") == "1", "Requires local PostgreSQL"
)
class EmbeddingOutboxTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        schema = "test_embedding_jobs_" + uuid4().hex
        admin = create_database_engine()
        self.addAsyncCleanup(admin.dispose)
        async with admin.begin() as conn:
            await conn.execute(CreateSchema(schema))

        async def drop():
            async with admin.begin() as conn:
                await conn.execute(DropSchema(schema, cascade=True))

        self.addAsyncCleanup(drop)
        self.engine = create_async_engine(
            database_url(), connect_args={"options": f"-csearch_path={schema}"}
        )
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as conn:
            await conn.run_sync(run_command, command.upgrade, "0017_search_embeddings")
            await conn.execute(text("INSERT INTO users (username) VALUES ('seller')"))
            await conn.execute(
                text("INSERT INTO regions (city, state_code) VALUES ('Boston', 'MA')")
            )
            await conn.execute(
                text("""
                    INSERT INTO listings (title, publisher_id, region_id)
                    SELECT 'Desk', users.id, regions.id FROM users CROSS JOIN regions
                """)
            )
            await conn.run_sync(run_command, command.upgrade, "head")

    async def test_backfill_edit_during_model_call_and_retry(self):
        async def edit_twice(title, description):
            self.assertEqual(title, "Desk")
            self.assertIsNone(await jobs.claim_job(self.engine))
            async with self.engine.begin() as conn:
                await conn.execute(text("UPDATE listings SET title = 'Lamp'"))
                await conn.execute(text("UPDATE listings SET description = 'New'"))
                await conn.execute(text("UPDATE listings SET price = 12"))
            return [1.0] * DIMENSIONS

        with patch.object(jobs, "embed_listing", side_effect=edit_twice):
            self.assertTrue(await jobs.process_job(self.engine))
        async with self.engine.begin() as conn:
            stored = await conn.scalar(text("SELECT 1 FROM listing_embeddings"))
            self.assertIsNone(stored)
            row = await conn.execute(
                text("SELECT target_revision, attempts FROM listing_embedding_jobs")
            )
            self.assertEqual(tuple(row.one()), (3, 0))
            before_retry = await conn.scalar(text("SELECT now()"))

        with patch.object(jobs, "embed_listing", side_effect=EmbeddingError("offline")):
            self.assertTrue(await jobs.process_job(self.engine))
        async with self.engine.begin() as conn:
            row = await conn.execute(
                text("""
                    SELECT job_status, attempts, lease_token, next_attempt_at > :before
                    FROM listing_embedding_jobs
                """),
                {"before": before_retry},
            )
            self.assertEqual(tuple(row.one()), ("pending", 1, None, True))
            await conn.execute(
                text("UPDATE listing_embedding_jobs SET next_attempt_at = now()")
            )

        vector = [1.0] * DIMENSIONS
        with patch.object(jobs, "embed_listing", return_value=vector) as embed:
            self.assertTrue(await jobs.process_job(self.engine))
            embed.assert_awaited_once_with("Lamp", "New")
            self.assertFalse(await jobs.process_job(self.engine))
        async with self.engine.begin() as conn:
            revision = await conn.scalar(
                text("SELECT search_revision FROM listing_embeddings")
            )
            self.assertEqual(revision, 3)

    async def test_rollback_visibility_and_expired_lease(self):
        async with self.engine.connect() as conn:
            await conn.execute(
                text("""
                    INSERT INTO listings (title, publisher_id, region_id)
                    SELECT 'New', users.id, regions.id FROM users CROSS JOIN regions
                """)
            )
            await conn.execute(text("UPDATE listings SET title = 'Aborted'"))
            count = await conn.scalar(
                text("SELECT count(*) FROM listing_embedding_jobs")
            )
            self.assertEqual(count, 2)
            await conn.rollback()
        async with self.engine.begin() as conn:
            await conn.execute(text("UPDATE listings SET status = 'hidden'"))
        self.assertIsNone(await jobs.claim_job(self.engine))
        async with self.engine.begin() as conn:
            await conn.execute(text("UPDATE listings SET status = 'available'"))
        first = await jobs.claim_job(self.engine)
        self.assertEqual(first["title"], "Desk")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE listing_embedding_jobs SET lease_expire_at = now()")
            )
        second = await jobs.claim_job(self.engine)
        self.assertNotEqual(first["lease_token"], second["lease_token"])
