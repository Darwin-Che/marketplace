"""Title suggestions and literal listing search for plain PostgreSQL."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.repositories.listings import PUBLICLY_VISIBLE, RELATIONSHIPS, listing_response
from app.schemas.listing import ListingsResponse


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
    """Rank exact titles before title substrings and description-only matches."""
    needle = func.lower(query.strip())
    title = func.lower(Listing.title)
    position = func.strpos(title, needle)
    in_title = position > 0
    in_description = func.strpos(func.lower(Listing.description), needle) > 0
    filters = (*PUBLICLY_VISIBLE, in_title | in_description)
    total = await session.scalar(
        select(func.count()).select_from(Listing).where(*filters)
    )
    rows = await session.scalars(
        select(Listing)
        .where(*filters)
        .options(*RELATIONSHIPS)
        .order_by(
            (title == needle).desc(),
            in_title.desc(),
            position,
            Listing.created_at.desc(),
            Listing.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return ListingsResponse(
        items=[listing_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
