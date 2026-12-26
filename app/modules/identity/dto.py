from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ExtractIdentityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, str_strip_whitespace=True)

    product_name: str = Field(min_length=2, max_length=500)


class ProductIdentity(BaseModel):
    """What identifies a product. Also the schema the LLM must follow, so no
    field has a default."""

    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, validate_by_name=True)

    brand: str | None
    product_line: str | None
    model: str | None
    product_type: str
    specs: list[str]
    keywords: list[str]
    search_query: str
