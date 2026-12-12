from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class Publisher(BaseModel):
    id: str
    name: str


class Region(BaseModel):
    id: str
    label: str
    state_code: str
    city: str
    postal_code: int | None


class Logistics(BaseModel):
    method: Literal["pickup", "dropoff", "delivery"]
    max_distance_km: float | None = Field(gt=0)


class Listing(BaseModel):
    id: str
    status: Literal["available", "hidden", "sold", "archived"]
    title: str
    description: str | None
    publisher: Publisher
    cover_image: str
    images: list[str]
    price: float = Field(ge=0)
    quantity: int = Field(ge=1)
    logistics: list[Logistics]
    region: Region
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ListingsResponse(BaseModel):
    items: list[Listing]
    total: int
    limit: int
    offset: int
