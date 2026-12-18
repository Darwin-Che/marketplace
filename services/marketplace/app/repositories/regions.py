"""Region search backed by the stored postal and city-only regions."""

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.region import Region
from app.repositories.state_names import STATE_NAMES
from app.schemas.listing import Region as RegionResponse


async def search_regions(session: AsyncSession, input: str) -> list[RegionResponse]:
    query = input.strip()
    if not query:
        return []
    query = query.lower()
    # A state can match its name or code; use the earlier of the two positions.
    state_positions = {}
    for code, name in STATE_NAMES.items():
        positions = [code.lower().find(query), name.lower().find(query)]
        matches = [position + 1 for position in positions if position >= 0]
        if matches:
            state_positions[code] = min(matches)
    postal_match = Region.postal_code.icontains(query, autoescape=True)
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
    label = (
        Region.city
        + ", "
        + Region.state_code
        + case((Region.postal_code != "", ", " + Region.postal_code), else_="")
    )
    regions = (
        await session.scalars(
            select(Region)
            .where(
                or_(
                    city_match,
                    Region.state_code.icontains(query, autoescape=True),
                    Region.state_code.in_(state_positions),
                    postal_match,
                )
            )
            .order_by(
                case((postal_match, 0), (city_match, 1), else_=2),
                case(
                    (postal_match, func.strpos(func.lower(Region.postal_code), query)),
                    (city_match, func.strpos(func.lower(Region.city), query)),
                    else_=state_position,
                ),
                func.lower(label),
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
