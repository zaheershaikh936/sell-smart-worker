"""Response fields match the frontend's `ListingSuggestions` type."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

SUGGESTIONS = 3


class SuggestListingRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True
    )

    product_name: str = Field(min_length=2, max_length=200)
    # Titles of the same product found online, to help identify the exact model.
    reference_titles: list[str] = Field(default=[], max_length=20)
    # Photos the seller has. Without it, images are not checked.
    image_count: int | None = Field(default=None, ge=0, le=100)


class ListingCheck(BaseModel):
    label: str
    ok: bool


class ListingSuggestions(BaseModel):
    score: int
    checks: list[ListingCheck]
    titles: list[str]
    descriptions: list[str]
    tags: list[list[str]]


class ListingItem(BaseModel):
    """One line the LLM writes: a title, a description or a set of tags."""

    type: Literal["title", "description", "tags"]
    text: str = ""
    tags: list[str] = []


class StatusEvent(BaseModel):
    message: str


class TextEvent(BaseModel):
    index: int
    text: str


class TagsEvent(BaseModel):
    index: int
    tags: list[str]
