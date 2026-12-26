import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.scrapping.amazon.dto import CamelModel

MAX_ASINS = 20
ASIN = re.compile(r"[A-Z0-9]{10}")


class CompetitorsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asins: list[str] = Field(min_length=1, max_length=MAX_ASINS)
    # Competitors returned for each ASIN.
    limit: int = Field(default=5, ge=1, le=10)

    @field_validator("asins")
    @classmethod
    def clean_asins(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip().upper() for value in values]
        if not all(ASIN.fullmatch(value) for value in cleaned):
            raise ValueError("each ASIN is exactly 10 letters or digits")
        return list(dict.fromkeys(cleaned))


class Price(CamelModel):
    amount_minor: int
    currency: str


class Listing(CamelModel):
    asin: str
    title: str
    link: str
    price: Price | None = None
    rating: float | None = None
    rating_count: int | None = None
    image_url: str | None = None


class ProductCompetitors(CamelModel):
    asin: str
    product: Listing
    search_query: str
    competitors: list[Listing]
    cached: bool = False


class FailedProduct(CamelModel):
    asin: str
    message: str


class Summary(CamelModel):
    total: int
    succeeded: int
    failed: int


class RivalSearch(BaseModel):
    """What the LLM returns to find rivals on Amazon."""

    model_config = ConfigDict(extra="forbid")

    brand: str | None
    search_words: str


class Picks(BaseModel):
    """What the LLM returns. It only chooses; every value comes from Amazon."""

    model_config = ConfigDict(extra="forbid")

    competitor_ids: list[int]
