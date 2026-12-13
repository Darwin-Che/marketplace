"""Validated JSON fixture formats and file discovery for demo seeds."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import (
    UUID4,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictInt,
    StringConstraints,
    model_validator,
)

NonemptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class FixtureModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class UserFixture(FixtureModel):
    id: UUID4
    username: NonemptyText


class RegionReference(FixtureModel):
    state_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
    city: NonemptyText
    postal_code: Annotated[str, StringConstraints(pattern=r"^[0-9]{5}$")] | None


class ImageFixture(FixtureModel):
    url: HttpUrl
    position: Annotated[StrictInt, Field(ge=0)]


class LogisticsFixture(FixtureModel):
    method: Literal["pickup", "dropoff", "delivery"]
    max_distance_km: Annotated[float, Field(gt=0, strict=True)] | None

    @model_validator(mode="after")
    def validate_distance(self):
        if self.method == "pickup" and self.max_distance_km is not None:
            raise ValueError("Pickup must have a null max_distance_km.")
        if self.method != "pickup" and self.max_distance_km is None:
            raise ValueError("Dropoff and delivery require max_distance_km.")
        return self


class ListingFixture(FixtureModel):
    id: UUID4
    publisher_id: UUID4
    title: Annotated[NonemptyText, Field(max_length=30)]
    description: str | None
    price: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
    quantity: Annotated[StrictInt, Field(ge=1)]
    status: Literal["available", "hidden", "sold", "archived"]
    region: RegionReference
    images: Annotated[list[ImageFixture], Field(min_length=1)]
    logistics: Annotated[list[LogisticsFixture], Field(min_length=1)]
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def validate_children_and_dates(self):
        if len({image.position for image in self.images}) != len(self.images):
            raise ValueError("Image positions must be unique within a listing.")
        if len({option.method for option in self.logistics}) != len(self.logistics):
            raise ValueError("Logistics methods must be unique within a listing.")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at.")
        return self


Model = TypeVar("Model", bound=FixtureModel)


@dataclass(frozen=True)
class Fixture(Generic[Model]):
    path: Path
    data: Model


def read_fixtures(source: Path, model: type[Model]) -> list[Fixture[Model]]:
    if source.is_file():
        paths = [source]
    elif source.is_dir():
        paths = sorted(source.rglob("*.json"))
    else:
        raise ValueError(f"{source}: fixture file or directory does not exist.")
    if not paths:
        raise ValueError(f"{source}: no JSON fixtures found.")
    fixtures = []
    ids = {}
    for path in paths:
        try:
            data = model.model_validate_json(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            raise ValueError(f"{path}: {error}") from error
        if data.id in ids:
            raise ValueError(f"{path}: duplicate id {data.id}, also in {ids[data.id]}.")
        ids[data.id] = path
        fixtures.append(Fixture(path, data))
    return fixtures
