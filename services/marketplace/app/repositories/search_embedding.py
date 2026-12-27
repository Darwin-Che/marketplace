"""Rank public, current listing embeddings by cosine distance."""

import json
import logging
import os
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.search_embeddings import embed_query, embeddings_enabled

logger = logging.getLogger(__name__)


def _minimum_similarity() -> float | None:
    raw = os.getenv("SEARCH_EMBEDDING_MIN_SIMILARITY", "").strip()
    if not raw:
        return 0.25
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if 0 <= value <= 1 else None


async def search_embedding(
    session: AsyncSession, query: str, limit: int = 100
) -> list[UUID]:
    if limit < 1 or not query.strip() or not embeddings_enabled():
        return []
    minimum = _minimum_similarity()
    if minimum is None:
        logger.warning(
            "SEARCH_EMBEDDING_MIN_SIMILARITY must be in [0, 1]; skipping vector search"
        )
        return []
    vector = await embed_query(query)
    # Filtering occurs after approximate index lookup. Let pgvector 0.8+ scan
    # further for current, visible rows without changing pooled session settings.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    # Bound the HNSW scan before applying the distance cutoff. No farther
    # neighbor can pass it. Only qualifying IDs reach fusion and pagination.
    result = await session.scalars(
        text("""
            WITH nearest AS MATERIALIZED (
                SELECT e.listing_id, e.embedding OPERATOR(public.<=>)
                    CAST(CAST(:embedding AS text) AS public.vector) AS distance
                FROM listing_embeddings AS e
                JOIN listings AS l ON l.id = e.listing_id
                JOIN users AS u ON u.id = l.publisher_id
                WHERE l.status = 'available'
                  AND u.status <> 'banned'
                  AND e.search_revision = l.search_revision
                ORDER BY distance
                LIMIT :limit
            )
            SELECT listing_id FROM nearest
            WHERE distance <= :max_distance
            ORDER BY distance, listing_id
        """),
        {
            "embedding": json.dumps(vector),
            "limit": limit,
            "max_distance": 1.0 - minimum,
        },
    )
    return list(result)
