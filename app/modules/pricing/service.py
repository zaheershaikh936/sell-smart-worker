import json
import logging

from app.common.tracing import traced
from app.integrations.llm.client import LlmClient, LlmError, LlmNotConfiguredError
from app.modules.pricing.calculator import quoted_prices, suggest_price
from app.modules.pricing.dto import Listing, PriceMatches, SuggestPriceRequest
from app.modules.pricing.prompts import MATCH_SYSTEM, SEARCH_SYSTEM

# Keeps the prompt within the model's token limits.
LISTINGS_PER_SOURCE = 40
TITLE_CHARS = 160
NOTES_CHARS = 6000

logger = logging.getLogger(__name__)


class NoComparablePriceError(Exception):
    pass


class PricingService:
    def __init__(self, llm: LlmClient, undercut_percent: float) -> None:
        self._llm = llm
        self._undercut_percent = undercut_percent

    @traced("worker.product_research")
    async def suggest(self, request: SuggestPriceRequest) -> float:
        listings = _priced_listings(request)
        if request.exact_listings_only:
            prices = [price for listing in listings if (price := listing.price_aed)]
        else:
            prices = await self._match_prices(request.product_name, listings)
        result = suggest_price(prices, self._undercut_percent)
        if result is None:
            raise NoComparablePriceError("No comparable price found for this product")
        return result

    async def _match_prices(self, product_name: str, listings: list[Listing]) -> list[float]:
        notes = await self._research(product_name)
        matches = await self._llm.extract(
            system=MATCH_SYSTEM,
            user=_match_input(product_name, listings, notes),
            schema=PriceMatches,
        )
        ids = {i for i in matches.matching_listing_ids if 0 <= i < len(listings)}
        prices = [price for i in ids if (price := listings[i].price_aed)]
        return prices + quoted_prices(matches.web_prices_aed, notes)

    async def _research(self, product_name: str) -> str:
        """Web search is extra evidence: without it, the listings still count."""
        try:
            notes = await self._llm.search_web(system=SEARCH_SYSTEM, user=product_name)
        except LlmNotConfiguredError:
            raise
        except LlmError as error:
            logger.warning("Web search skipped: %s", error)
            return ""
        return notes[:NOTES_CHARS]


def _priced_listings(request: SuggestPriceRequest) -> list[Listing]:
    sources = (request.google_shopping, request.amazon, request.noon)
    return [
        listing
        for source in sources
        for listing in [item for item in source if item.price_aed][:LISTINGS_PER_SOURCE]
    ]


def _match_input(product_name: str, listings: list[Listing], notes: str) -> str:
    return json.dumps(
        {
            "target_product": product_name,
            "listings": [
                {"id": i, "title": item.title[:TITLE_CHARS], "price_aed": item.price_aed}
                for i, item in enumerate(listings)
            ],
            "web_notes": notes,
        },
        ensure_ascii=False,
    )
