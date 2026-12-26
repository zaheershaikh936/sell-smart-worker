import datetime as dt

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """camelCase JSON, the same as the NestJS API."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Review(CamelModel):
    id: str
    author: str | None = None
    rating: float | None = None
    title: str | None = None
    body: str | None = None
    date: dt.date | None = None
    country: str | None = None
    verified_purchase: bool = False
    variant: str | None = None
    helpful_votes: int = 0


class StarShare(CamelModel):
    stars: int
    percent: int


class ProductReviews(CamelModel):
    asin: str
    source: str
    link: str
    title: str
    rating: float | None = None
    rating_count: int | None = None
    rating_breakdown: list[StarShare] = []
    # Only the reviews Amazon shows on the product page, never all of them.
    reviews: list[Review] = []
    fetched_at: dt.datetime
    cached: bool = False
