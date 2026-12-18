"""Region search backed by the stored postal and city-only regions."""

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.region import Region
from app.repositories.state_names import STATE_NAMES
from app.schemas.listing import Region as RegionResponse


async def search_regions(
    session: AsyncSession,
    input: str,
    *,
    city: str | None = None,
    state_code: str | None = None,
) -> list[RegionResponse]:
    query = input.strip()
    if not query:
        return []
    query = query.lower()
    if query.isascii() and query.isdigit():
        # Numeric input searches ZIP regions only, including partial ZIPs.
        predicate = Region.postal_code.icontains(query, autoescape=True)
        ranking = (func.strpos(Region.postal_code, query),)
    else:
        # A state can match its name or code; use the earlier position.
        state_positions = {}
        for code, name in STATE_NAMES.items():
            positions = [code.lower().find(query), name.lower().find(query)]
            matches = [position + 1 for position in positions if position >= 0]
            if matches:
                state_positions[code] = min(matches)
        city_match = Region.city.icontains(query, autoescape=True)
        state_position = (
            case(
                state_positions,
                value=func.upper(Region.state_code),
                else_=func.strpos(func.lower(Region.state_code), query),
            )
            if state_positions
            else func.strpos(func.lower(Region.state_code), query)
        )
        predicate = and_(
            Region.postal_code.is_(None),
            or_(
                city_match,
                Region.state_code.icontains(query, autoescape=True),
                Region.state_code.in_(state_positions),
            ),
        )
        ranking = (
            case((city_match, 0), else_=1),
            case(
                (city_match, func.strpos(func.lower(Region.city), query)),
                else_=state_position,
            ),
        )
    if city is not None:
        predicate = and_(predicate, func.lower(Region.city) == city.strip().lower())
    if state_code is not None:
        predicate = and_(
            predicate, func.lower(Region.state_code) == state_code.strip().lower()
        )
    regions = (
        await session.scalars(
            select(Region)
            .where(predicate)
            .order_by(
                *ranking,
                # Compare fields separately so label punctuation cannot put
                # "New York Mills, MN" before "New York, NY".
                func.lower(Region.city),
                func.lower(Region.state_code),
                Region.postal_code.asc().nulls_first(),
                Region.id,
            )
            .limit(20)
        )
    ).all()
    return [
        RegionResponse(
            id=str(region.id),
            label=region.label,
            city=region.city,
            state_code=region.state_code,
            postal_code=region.postal_code,
        )
        for region in regions
    ]
