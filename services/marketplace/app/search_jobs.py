"""Durable, coalescing listing embedding jobs. No transaction spans model I/O."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.search_embeddings import EmbeddingError, embed_listing, embeddings_enabled

logger = logging.getLogger(__name__)


async def claim_job(engine: AsyncEngine):
    # A new token fences out a previous worker even for the same revision.
    async with engine.begin() as conn:
        result = await conn.execute(
            text("""
                WITH candidate AS (
                    SELECT j.listing_id, l.title, l.description
                    FROM listing_embedding_jobs j
                    JOIN listings l ON l.id = j.listing_id
                    JOIN users u ON u.id = l.publisher_id
                    WHERE l.status = 'available' AND u.status <> 'banned'
                      AND l.search_revision = j.target_revision
                      AND ((j.job_status = 'pending' AND j.next_attempt_at <= now())
                           OR j.lease_expire_at <= now())
                    ORDER BY j.next_attempt_at, j.listing_id
                    LIMIT 1 FOR UPDATE OF j SKIP LOCKED
                )
                UPDATE listing_embedding_jobs j
                SET job_status = 'running', attempts = j.attempts + 1,
                    lease_token = gen_random_uuid(),
                    lease_expire_at = now() + interval '60 seconds'
                FROM candidate c WHERE j.listing_id = c.listing_id
                RETURNING j.listing_id, j.target_revision, j.lease_token,
                          c.title, c.description
            """)
        )
        return result.mappings().one_or_none()


async def process_job(engine: AsyncEngine) -> bool:
    job = await claim_job(engine)
    if job is None:
        return False
    try:
        async with asyncio.timeout(45):
            vector = await embed_listing(job["title"], job["description"])
            encoded = json.dumps(vector, allow_nan=False)
    except (EmbeddingError, TimeoutError, ValueError) as exc:
        logger.warning("Retrying listing embedding after %s", type(exc).__name__)
        async with engine.begin() as conn:
            await conn.execute(
                text("""
                    UPDATE listing_embedding_jobs
                    SET job_status = 'pending', lease_token = NULL,
                        lease_expire_at = NULL,
                        next_attempt_at = now() + interval '1 second'
                            * least(300, 2 ^ least(attempts, 9))
                    WHERE listing_id = :listing_id AND lease_token = :lease_token
                """),
                job,
            )
        return True

    # Lock in the same order as an edit: listing, then job. A later edit
    # invalidates the token. A failed write also rolls back the job deletion.
    async with engine.begin() as conn:
        current = await conn.scalar(
            text("""
                SELECT 1 FROM listings
                WHERE id = :listing_id AND search_revision = :target_revision
                FOR UPDATE
            """),
            job,
        )
        if not current:
            return True
        owned = await conn.scalar(
            text("""
                DELETE FROM listing_embedding_jobs
                WHERE listing_id = :listing_id AND target_revision = :target_revision
                  AND lease_token = :lease_token AND lease_expire_at > clock_timestamp()
                RETURNING 1
            """),
            job,
        )
        if owned:
            await conn.execute(
                text("""
                    INSERT INTO listing_embeddings
                        (listing_id, embedding, search_revision, generated_at)
                    VALUES (:listing_id, CAST(CAST(:vector AS text) AS public.vector),
                            :target_revision, now())
                    ON CONFLICT (listing_id) DO UPDATE SET
                        embedding = EXCLUDED.embedding,
                        search_revision = EXCLUDED.search_revision,
                        generated_at = EXCLUDED.generated_at
                    WHERE listing_embeddings.search_revision < EXCLUDED.search_revision
                """),
                {**job, "vector": encoded},
            )
    return True


async def run_worker(engine: AsyncEngine) -> None:
    while True:
        try:
            if await process_job(engine):
                continue
        except Exception as exc:
            # Leave a failed claim to expire. Do not log SQL parameters or text.
            logger.warning("Embedding worker paused after %s", type(exc).__name__)
        await asyncio.sleep(2)


@asynccontextmanager
async def embedding_worker(engine: AsyncEngine):
    if not embeddings_enabled():
        yield
        return
    task = asyncio.create_task(run_worker(engine))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
