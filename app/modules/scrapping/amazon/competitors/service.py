import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable

from app.common.cache import ResultCache
from app.common.tracing import traced
from app.integrations.amazon.client import (
    AmazonBlockedError,
    AmazonClient,
    AmazonNotFoundError,
    AmazonUnavailableError,
)
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.scrapping.amazon.competitors.dto import (
    CompetitorsRequest,
    FailedProduct,
    Listing,
    Picks,
    ProductCompetitors,
    RivalSearch,
)
from app.modules.scrapping.amazon.competitors.parser import parse_search, parse_target
from app.modules.scrapping.amazon.competitors.prompts import PICK_SYSTEM, QUERY_SYSTEM

AT_ONCE = 2
ATTEMPTS = 2
RETRY_DELAY_SECONDS = 3.0
MAX_CANDIDATES = 30
TITLE_CHARS = 200
QUERY_CHARS = 100
# A price this far from the target's is usually an accessory or another class.
PRICE_RANGE = (0.4, 2.5)
STOPPED = "Skipped: Amazon refused an earlier request. Try again later."

logger = logging.getLogger(__name__)


class CompetitorService:
    def __init__(
        self, client: AmazonClient, llm: LlmClient, cache: ResultCache[ProductCompetitors]
    ) -> None:
        self._client = client
        self._llm = llm
        self._cache = cache
        self._blocked = False

    async def find(
        self, request: CompetitorsRequest
    ) -> AsyncIterator[ProductCompetitors | FailedProduct]:
        """One result for each ASIN, in the order they finish."""
        slots = asyncio.Semaphore(AT_ONCE)

        async def one(asin: str) -> ProductCompetitors | FailedProduct:
            async with slots:
                return await self._result(asin, request)

        tasks = [asyncio.create_task(one(asin)) for asin in request.asins]
        try:
            for done in asyncio.as_completed(tasks):
                yield await done
        finally:
            # The caller may have gone away: stop loading pages.
            for task in tasks:
                task.cancel()

    async def _result(
        self, asin: str, request: CompetitorsRequest
    ) -> ProductCompetitors | FailedProduct:
        """A failure belongs to its own ASIN and does not stop the others."""
        key = f"{asin}:{request.limit}"
        if saved := self._cache.get(key):
            return saved
        if self._blocked:
            return FailedProduct(asin=asin, message=STOPPED)
        try:
            result = await self._search(asin, request)
        except AmazonBlockedError as error:
            self._blocked = True
            return FailedProduct(asin=asin, message=str(error))
        except (AmazonNotFoundError, AmazonUnavailableError, LlmError) as error:
            return FailedProduct(asin=asin, message=str(error))
        except Exception:
            logger.exception("Competitor search failed for %s", asin)
            return FailedProduct(asin=asin, message="Internal server error")
        self._cache.put(key, result)
        return result

    @traced("worker.competitor_search")
    async def _search(self, asin: str, request: CompetitorsRequest) -> ProductCompetitors:
        target = await self._read(
            lambda: self._client.product_page(asin), lambda html: parse_target(html, asin)
        )
        rivals = await self._llm.extract(
            system=QUERY_SYSTEM, user=target.title[:TITLE_CHARS], schema=RivalSearch
        )
        query = rivals.search_words.strip()[:QUERY_CHARS]
        prices = _price_range(target)
        found = await self._read(lambda: self._client.search_page(query, prices), parse_search)
        candidates = _candidates(found, target, rivals.brand, set(request.asins))
        competitors = await self._pick(target, candidates)
        return ProductCompetitors(
            asin=asin,
            product=target,
            search_query=query,
            competitors=competitors[: request.limit],
        )

    async def _read[T](self, load: Callable[[], Awaitable[str]], parse: Callable[[str], T]) -> T:
        """Loads and reads a page, trying again once if it arrives unreadable."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return await asyncio.to_thread(parse, await load())
            except AmazonBlockedError:
                raise
            except AmazonUnavailableError:
                if attempt == ATTEMPTS:
                    raise
                await asyncio.sleep(RETRY_DELAY_SECONDS)
        raise AssertionError("unreachable")

    async def _pick(self, target: Listing, candidates: list[Listing]) -> list[Listing]:
        if not candidates:
            return []
        data = {
            "target": target.title[:TITLE_CHARS],
            "candidates": [
                {"id": i, "title": item.title[:TITLE_CHARS]} for i, item in enumerate(candidates)
            ],
        }
        picks = await self._llm.extract(
            system=PICK_SYSTEM, user=json.dumps(data, ensure_ascii=False), schema=Picks
        )
        ids = dict.fromkeys(i for i in picks.competitor_ids if 0 <= i < len(candidates))
        return [candidates[i] for i in ids]


def _price_range(target: Listing) -> tuple[int, int] | None:
    if not target.price:
        return None
    low, high = PRICE_RANGE
    return int(target.price.amount_minor * low), int(target.price.amount_minor * high)


def _candidates(
    found: list[Listing], target: Listing, brand: str | None, own: set[str]
) -> list[Listing]:
    """Other brands, not the seller's own ASINs, in a comparable price range."""
    prices = _price_range(target)
    same_brand = re.compile(rf"\b{re.escape(brand)}\b", re.IGNORECASE) if brand else None
    return [
        item
        for item in found
        if item.asin not in own
        and item.price
        and not (same_brand and same_brand.search(item.title))
        and (prices is None or prices[0] <= item.price.amount_minor <= prices[1])
    ][:MAX_CANDIDATES]
