from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class CreateLogistics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Literal["pickup", "dropoff", "delivery"]
    max_distance_km: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_distance(self):
        if self.method == "pickup" and self.max_distance_km is not None:
            raise ValueError("Pickup must not have a distance")
        if self.method != "pickup" and self.max_distance_km is None:
            raise ValueError("Enter a preferred distance greater than 0 km")
        return self


class CreateListing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str = Field(min_length=1, max_length=1000)
    price: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    quantity: int = Field(default=1, ge=1, le=2147483647, strict=True)
    region_id: UUID
    status: Literal["available", "hidden"] = "available"
    image_ids: list[UUID] = Field(default_factory=list, max_length=5)
    logistics: list[CreateLogistics] = Field(min_length=1, max_length=3)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 30 or "\n" in value or "\r" in value:
            raise ValueError("Enter a title of 1 to 30 characters on one line")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a description")
        return value

    @field_validator("logistics")
    @classmethod
    def unique_methods(cls, value: list[CreateLogistics]) -> list[CreateLogistics]:
        if len({option.method for option in value}) != len(value):
            raise ValueError("Choose each logistics method only once")
        return value

    @field_validator("image_ids")
    @classmethod
    def unique_images(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Choose each image only once")
        return value


class UpdateListing(CreateListing):
    status: Literal["available", "hidden", "sold", "archived"] = "available"


class Publisher(BaseModel):
    id: str
    name: str


class Region(BaseModel):
    id: str
    label: str
    state_code: str
    city: str
    postal_code: str | None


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


class EditableListing(Listing):
    # Ordered existing image row IDs; updates may mix these with new upload IDs.
    image_ids: list[UUID]


class ListingsResponse(BaseModel):
    items: list[Listing]
    total: int
    limit: int
    offset: int
