import asyncio
import json
import logging

from app.common.cache import ResultCache
from app.common.tracing import traced
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.product_form.dto import ProductForm
from app.modules.product_form.grounding import ground
from app.modules.product_form.prompts import FORM_SYSTEM, SEARCH_SYSTEM

CACHE_SECONDS = 7 * 24 * 60 * 60
# A seller is waiting: the search and each model attempt are cut off.
SEARCH_SECONDS = 10.0
ATTEMPT_SECONDS = 6.0
MAX_NOTES_CHARS = 4000

logger = logging.getLogger(__name__)


class ProductFormService:
    def __init__(self, llm: LlmClient, cache: ResultCache[ProductForm]) -> None:
        self._llm = llm
        self._cache = cache

    @traced("worker.product_form")
    async def questions(self, product_name: str) -> ProductForm:
        key = " ".join(product_name.lower().split())
        if saved := self._cache.get(key):
            # The pre-filled values are re-read from this request's spelling.
            return ground(saved, product_name, _options_of(saved))
        notes = await self._search(product_name)
        draft = await self._llm.extract(
            system=FORM_SYSTEM,
            user=json.dumps({"productName": product_name, "searchNotes": notes}),
            schema=ProductForm,
            attempt_seconds=ATTEMPT_SECONDS,
        )
        form = ground(draft, product_name, notes)
        # A form made without a search is weaker, so it is not kept.
        if notes is not None:
            self._cache.put(key, form)
        return form

    async def _search(self, product_name: str) -> str | None:
        try:
            async with asyncio.timeout(SEARCH_SECONDS):
                notes = await self._llm.search_web(
                    system=SEARCH_SYSTEM, user=json.dumps({"productName": product_name})
                )
        except (LlmError, TimeoutError) as error:
            logger.warning("Product search failed: %s", type(error).__name__)
            return None
        return notes[:MAX_NOTES_CHARS]


def _options_of(form: ProductForm) -> str:
    """The saved options were already checked against the notes."""
    return "\n".join(option for field in form.fields for option in field.options)
