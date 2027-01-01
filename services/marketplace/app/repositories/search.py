"""Public listing title suggestions and paginated BM25 matches."""

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.repositories.listings import PUBLICLY_VISIBLE, RELATIONSHIPS, listing_response
from app.repositories.search_bm25 import search_bm25
from app.schemas.listing import ListingsResponse

MAX_CANDIDATES = 100


async def suggest_titles(session: AsyncSession, query: str) -> list[str]:
    """Return up to six distinct public titles, preferring title prefixes."""
    title = func.lower(Listing.title)
    at_start = func.starts_with(title, func.lower(query))
    # Only the word boundary is a pattern. Bind the escaped prefix as data.
    pattern = r"(^|[^[:alnum:]])" + re.escape(query)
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
        .where(*PUBLICLY_VISIBLE, Listing.title.regexp_match(pattern, flags="i"))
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
    ranked = await search_bm25(session, query, MAX_CANDIDATES)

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
