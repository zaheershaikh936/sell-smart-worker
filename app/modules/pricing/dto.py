from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

MAX_LISTINGS = 100
CURRENCY = "AED"
MINOR_UNITS = 100


class Money(BaseModel):
    """The backend's price shape: integer fils plus a currency code."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    amount_minor: int = Field(ge=0)
    currency: str


class Listing(BaseModel):
    """One product found online. Other fields (link, rating...) are ignored."""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=1, max_length=500)
    # A plain number is AED; an object is the backend's shape.
    price: float | Money | None = None

    @property
    def price_aed(self) -> float | None:
        if isinstance(self.price, Money):
            if self.price.currency != CURRENCY:
                return None
            value = self.price.amount_minor / MINOR_UNITS
        else:
            value = self.price or 0
        return value if value > 0 else None


class SuggestPriceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, populate_by_name=True)

    product_name: str = Field(min_length=2, max_length=200)
    exact_listings_only: bool = False
    google_shopping: list[Listing] = Field(default=[], max_length=MAX_LISTINGS)
    amazon: list[Listing] = Field(default=[], max_length=MAX_LISTINGS)
    noon: list[Listing] = Field(default=[], max_length=MAX_LISTINGS)

    @model_validator(mode="after")
    def product_name_is_not_blank(self) -> "SuggestPriceRequest":
        if not self.product_name.strip():
            raise ValueError("productName must not be blank")
        return self


class PriceMatches(BaseModel):
    """What the LLM returns. It picks items; it does not calculate."""

    model_config = ConfigDict(extra="forbid")

    matching_listing_ids: list[int]
    web_prices_aed: list[float]
