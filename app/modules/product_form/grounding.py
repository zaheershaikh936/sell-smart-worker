"""Enforces the rules on a drafted form, so nothing is guessed or invented."""

import re

from app.common.grounding import NameWords, said, spaced_parts
from app.integrations.llm.client import LlmError
from app.modules.product_form.dto import FormField, ProductForm

MIN_FIELDS = 3
MAX_FIELDS = 8
MAX_REQUIRED = 4
MIN_OPTIONS = 2
MAX_OPTIONS = 15
NEVER_ASKED = {"price", "stock", "condition"}

BRAND_FIELD = FormField(
    key="brand",
    label="Brand",
    role="brand",
    type="text",
    options=[],
    unit=None,
    required=True,
    value=None,
)


def ground(draft: ProductForm, product_name: str, notes: str | None) -> ProductForm:
    """`notes` is None when there was no web search: then no options can be offered."""
    product_type = draft.product_type.strip()
    if not product_type:
        raise LlmError("The LLM did not say what the product is")
    name = NameWords(product_name)
    found = spaced_parts(notes or "")
    fields = [_clean(field, name, found, notes is not None) for field in _allowed(draft.fields)]
    if len(fields) < MIN_FIELDS:
        raise LlmError("The LLM gave too few questions")
    return ProductForm(
        category=draft.category.strip().lower(),
        product_type=product_type,
        fields=_limit_required(fields),
    )


def _allowed(fields: list[FormField]) -> list[FormField]:
    """Unique, permitted questions, with a brand question, up to the maximum."""
    unique: dict[str, FormField] = {}
    for field in fields:
        key = re.sub(r"[^a-z]+", "_", field.key.lower()).strip("_")
        if key and not NEVER_ASKED & set(key.split("_")):
            unique.setdefault(key, field.model_copy(update={"key": key}))
    found = list(unique.values())
    brand = next((field for field in found if field.role == "brand"), None)
    if not brand:
        return [BRAND_FIELD, *(field for field in found if field.key != "brand")][:MAX_FIELDS]
    kept = found[:MAX_FIELDS]
    return kept if brand in kept else [*kept[:-1], brand]


def _clean(field: FormField, name: NameWords, notes: str, searched: bool) -> FormField:
    options: list[str] = []
    if field.type == "select":
        stripped = (option.strip() for option in field.options)
        options = list(dict.fromkeys(option for option in stripped if said(option, notes)))
    kind = field.type
    if not searched or (kind == "select" and len(options) < MIN_OPTIONS):
        kind = "text"
    return field.model_copy(
        update={
            "type": kind,
            "options": options[:MAX_OPTIONS] if kind == "select" else [],
            "unit": (field.unit or "").strip() or None,
            "value": name.find(field.value),
        }
    )


def _limit_required(fields: list[FormField]) -> list[FormField]:
    required = [field.key for field in fields if field.required][:MAX_REQUIRED]
    return [field.model_copy(update={"required": field.key in required}) for field in fields]
