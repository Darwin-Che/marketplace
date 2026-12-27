"""Retrieve a bounded set of public listings and paginate the fused ranking."""

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.repositories.listings import PUBLICLY_VISIBLE, RELATIONSHIPS, listing_response
from app.repositories.search_bm25 import search_bm25
from app.repositories.search_embedding import search_embedding
from app.schemas.listing import ListingsResponse
from app.search_embeddings import EmbeddingError
from app.search_ranking import reciprocal_rank_fusion

logger = logging.getLogger(__name__)
CANDIDATES_PER_SOURCE = 100


async def suggest_titles(session: AsyncSession, query: str) -> list[str]:
    """Only project title strings. Typing never triggers embedding or hydration."""
    title = func.lower(Listing.title)
    prefix = func.lower(query)
    at_start = func.starts_with(title, prefix)
    # Check word boundaries only for titles containing the literal input.
    # Titles are at most 30 characters. No query text is interpreted as a pattern.
    last = func.length(title) - func.length(prefix)
    boundary = func.generate_series(1, last).column_valued("boundary")
    at_word = (
        select(1)
        .where(
            func.substr(title, boundary, 1).regexp_match("[^[:alnum:]]"),
            func.starts_with(func.substr(title, boundary + 1), prefix),
        )
        .correlate(Listing)
        .exists()
    )
    newest = func.row_number().over(
        partition_by=title,
        order_by=(Listing.created_at.desc(), Listing.id.desc()),
    )
    matches = (
        select(
            Listing.title,
            Listing.created_at,
            Listing.id,
            at_start.label("at_start"),
            newest.label("position"),
        )
        .where(*PUBLICLY_VISIBLE, func.strpos(title, prefix) > 0, at_start | at_word)
        .subquery()
    )
    titles = await session.scalars(
        select(matches.c.title)
        .where(matches.c.position == 1)
        .order_by(
            matches.c.at_start.desc(),
            matches.c.created_at.desc(),
            matches.c.id.desc(),
        )
        .limit(6)
    )
    return list(titles)


async def search_listings(
    session: AsyncSession, query: str, limit: int, offset: int
) -> ListingsResponse:
    # The optional HTTP call takes place before acquiring a database connection.
    try:
        semantic = await search_embedding(session, query, CANDIDATES_PER_SOURCE)
    except EmbeddingError:
        logger.warning("Embedding unavailable, serving keyword results")
        semantic = []
    lexical = await search_bm25(session, query, CANDIDATES_PER_SOURCE)
    ranked = reciprocal_rank_fusion(lexical, semantic)

    if ranked:
        visible = await session.scalars(
            select(Listing.id).where(*PUBLICLY_VISIBLE, Listing.id.in_(ranked))
        )
        allowed = set(visible)
        ranked = [key for key in ranked if key in allowed]

    page = ranked[offset : offset + limit]
    items = []
    if page:
        rows = await session.scalars(
            select(Listing)
            .where(*PUBLICLY_VISIBLE, Listing.id.in_(page))
            .options(*RELATIONSHIPS)
        )
        by_id = {row.id: row for row in rows}
        items = [listing_response(by_id[key]) for key in page if key in by_id]
    return ListingsResponse(items=items, total=len(ranked), limit=limit, offset=offset)
