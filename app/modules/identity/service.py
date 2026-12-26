import json

from app.common.grounding import NameWords
from app.common.tracing import traced
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.identity.dto import ProductIdentity
from app.modules.identity.prompts import SYSTEM

MAX_KEYWORDS = 6
MAX_QUERY_CHARS = 100
MAX_TYPE_CHARS = 60


class IdentityService:
    def __init__(self, llm: LlmClient) -> None:
        self._llm = llm

    @traced("worker.identity")
    async def extract(self, product_name: str) -> ProductIdentity:
        draft = await self._llm.extract(
            system=SYSTEM,
            user=json.dumps({"productName": product_name}, ensure_ascii=False),
            schema=ProductIdentity,
        )
        return _grounded(draft, product_name)


def _grounded(draft: ProductIdentity, product_name: str) -> ProductIdentity:
    """Drops everything the name does not say. Only productType is the model's own."""
    product_type = draft.product_type.strip()[:MAX_TYPE_CHARS]
    if not product_type:
        raise LlmError("The LLM did not say what the product is")
    name = NameWords(product_name)
    query = name.keep_words(draft.search_query) or name.keep_words(product_name)
    return ProductIdentity(
        brand=name.find(draft.brand),
        product_line=name.find(draft.product_line),
        model=name.find(draft.model),
        product_type=product_type,
        specs=_found(name, draft.specs),
        keywords=_found(name, draft.keywords)[:MAX_KEYWORDS],
        search_query=_shortened(query),
    )


def _found(name: NameWords, values: list[str]) -> list[str]:
    return list(dict.fromkeys(found for value in values if (found := name.find(value))))


def _shortened(words: list[str]) -> str:
    """Whole words only, up to the length limit."""
    query = ""
    for word in words:
        longer = f"{query} {word}".strip()
        if len(longer) > MAX_QUERY_CHARS:
            break
        query = longer
    return query or words[0][:MAX_QUERY_CHARS] if words else ""
