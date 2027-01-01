"""Keyword retrieval over the public catalog, ordered by BM25 relevance."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def search_bm25(
    session: AsyncSession, query: str, limit: int = 100
) -> list[UUID]:
    if not query.strip() or limit < 1:
        return []
    # Match tokenized text instead of parsing a user-supplied query language.
    # Check seller visibility before LIMIT so private hits cannot crowd out results.
    ids = await session.scalars(
        text("""
            SELECT l.id FROM listings AS l
            JOIN users AS u ON u.id = l.publisher_id
            WHERE l.status = 'available' AND u.status <> 'banned'
              AND (l.title ||| CAST(:query AS text)
                   OR l.description ||| CAST(:query AS text))
            ORDER BY pdb.score(l.id) DESC, l.id
            LIMIT :limit
        """),
        {"query": query.strip(), "limit": limit},
    )
    return list(ids)
