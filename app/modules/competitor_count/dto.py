from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

Platform = Literal["Amazon.ae", "Noon"]
Query = Annotated[str, StringConstraints(min_length=2, max_length=200)]
Detail = Annotated[str, StringConstraints(max_length=200)] | None
MAX_NOON_LISTINGS = 100


class NoonListing(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=1000)
    brand: Detail = None


class CountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, str_strip_whitespace=True)

    product_name: Query
    product_type: Detail = None
    brand: Detail = None
    model: Detail = None
    search_query: Query
    noon_listings: list[NoonListing] | None = Field(default=None, max_length=MAX_NOON_LISTINGS)
    refresh: bool = False

    @field_validator("product_type", "brand", "model")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        return value or None


class PlatformCount(BaseModel):
    platform: Platform
    count: int


class CompetitorCount(BaseModel):
    platforms: list[PlatformCount]
    unavailable: list[Platform]


class Matches(BaseModel):
    """What the LLM returns: the ids of the listings that count."""

    model_config = ConfigDict(extra="forbid")

    matching_ids: list[int]
