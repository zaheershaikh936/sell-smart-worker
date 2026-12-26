"""Matches the NestJS backend: camelCase in and out."""

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)


class Festival(_Request):
    name: str = Field(min_length=1, max_length=100)
    start_date: str = Field(max_length=10)
    end_date: str = Field(max_length=10)
    tentative: bool = False


class DiscountRange(_Request):
    min: float = Field(ge=0, le=100)
    max: float = Field(ge=0, le=100)


class OfferType(_Request):
    id: str = Field(min_length=1, max_length=60)
    platform: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=60)
    rule: str = Field(max_length=300)
    # Null when the offer is not a price discount.
    discount: DiscountRange | None


class SuggestOffersRequest(_Request):
    product_name: str = Field(min_length=2, max_length=200)
    price_aed: float | None = Field(default=None, gt=0)
    min_offers_per_festival: int = Field(default=3, ge=1, le=6)
    festivals: list[Festival] = Field(min_length=1, max_length=12)
    offer_types: list[OfferType] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def enough_offer_types(self) -> "SuggestOffersRequest":
        if len({item.id for item in self.offer_types}) < self.min_offers_per_festival:
            raise ValueError("offerTypes has fewer types than minOffersPerFestival")
        return self


class _Answer(BaseModel):
    """Also the schema the LLM must follow, so no field has a default."""

    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, validate_by_name=True)


class Offer(_Answer):
    offer_type: str
    title: str
    tag: str
    description: str
    discount_percent: float | None
    is_best: bool


class FestivalOffers(_Answer):
    name: str
    offers: list[Offer]


class Offers(_Answer):
    festivals: list[FestivalOffers]
