from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

Role = Literal["brand", "productLine", "model", "spec", "keyword"]
FieldType = Literal["select", "text", "number"]


class QuestionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, str_strip_whitespace=True)

    product_name: str = Field(min_length=2, max_length=200)


class FormField(BaseModel):
    """One question. Also part of the schema the LLM follows, so no defaults."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    role: Role
    type: FieldType
    options: list[str]
    unit: str | None
    required: bool
    value: str | None


class ProductForm(BaseModel):
    model_config = ConfigDict(extra="forbid", alias_generator=to_camel, validate_by_name=True)

    category: str
    product_type: str
    fields: list[FormField]
