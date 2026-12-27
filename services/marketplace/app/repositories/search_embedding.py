"""Rank public, current listing embeddings by cosine distance."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.search_embeddings import embed_query, embeddings_enabled


async def search_embedding(
    session: AsyncSession, query: str, limit: int = 100
) -> list[UUID]:
    if limit < 1 or not query.strip() or not embeddings_enabled():
        return []
    vector = await embed_query(query)
    # Filtering occurs after approximate index lookup. Let pgvector 0.8+ scan
    # further for current, visible rows without changing pooled session settings.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    result = await session.scalars(
        text(
            """
            SELECT e.listing_id
            FROM listing_embeddings AS e
            JOIN listings AS l ON l.id = e.listing_id
            JOIN users AS u ON u.id = l.publisher_id
            WHERE l.status = 'available'
              AND u.status <> 'banned'
              AND e.search_revision = l.search_revision
            ORDER BY e.embedding OPERATOR(public.<=>)
                CAST(CAST(:embedding AS text) AS public.vector)
            LIMIT :limit
            """
        ),
        {"embedding": json.dumps(vector), "limit": limit},
    )
    return list(result)
