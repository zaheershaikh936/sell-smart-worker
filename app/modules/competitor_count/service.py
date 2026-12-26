import asyncio
import json
import logging
from collections.abc import Coroutine
from typing import Any

from app.common.cache import ResultCache
from app.common.tracing import traced
from app.integrations.amazon.client import (
    AmazonBlockedError,
    AmazonClient,
    AmazonNotFoundError,
    AmazonUnavailableError,
)
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.competitor_count.dto import (
    CompetitorCount,
    CountRequest,
    Matches,
    Platform,
    PlatformCount,
)
from app.modules.competitor_count.prompts import MATCH_SYSTEM
from app.modules.competitor_count.rules import Candidate, is_possible
from app.modules.scrapping.amazon.competitors.dto import Listing
from app.modules.scrapping.amazon.competitors.parser import parse_search

CACHE_SECONDS = 24 * 60 * 60
SEARCH_PAGES = 3
PAGE_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 2.0
BATCH_SIZE = 40
BATCHES_AT_ONCE = 2
TITLE_CHARS = 160
ATTEMPT_SECONDS = 12.0
# The caller is promised an answer within 60 seconds.
PLATFORM_SECONDS = 55.0
CHECK_ERRORS = (
    AmazonBlockedError,
    AmazonNotFoundError,
    AmazonUnavailableError,
    LlmError,
    TimeoutError,
)

logger = logging.getLogger(__name__)


class NothingCheckedError(Exception):
    """No platform could be checked. `llm_error` is set if the AI was a cause."""

    def __init__(self, llm_error: LlmError | None) -> None:
        super().__init__("No platform could be checked")
        self.llm_error = llm_error


class CompetitorCountService:
    def __init__(
        self, client: AmazonClient, llm: LlmClient, cache: ResultCache[CompetitorCount]
    ) -> None:
        self._client = client
        self._llm = llm
        self._cache = cache

    @traced("worker.competitor_count")
    async def count(self, request: CountRequest) -> CompetitorCount:
        key = request.model_dump_json(exclude={"refresh"})
        if not request.refresh and (saved := self._cache.get(key)):
            return saved
        checks: dict[Platform, asyncio.Task[int]] = {
            "Amazon.ae": asyncio.create_task(self._limited(self._amazon(request))),
        }
        if request.noon_listings is not None:
            checks["Noon"] = asyncio.create_task(self._limited(self._noon(request)))
        result = await self._collect(checks, noon_checked="Noon" in checks)
        # An incomplete answer is not kept, so the next call tries again.
        if not result.unavailable:
            self._cache.put(key, result)
        return result

    async def _collect(
        self, checks: dict[Platform, asyncio.Task[int]], *, noon_checked: bool
    ) -> CompetitorCount:
        await asyncio.wait(checks.values())
        counts: list[PlatformCount] = []
        unavailable: list[Platform] = [] if noon_checked else ["Noon"]
        llm_error: LlmError | None = None
        for platform, task in checks.items():
            error = task.exception()
            if error is None:
                counts.append(PlatformCount(platform=platform, count=task.result()))
                continue
            if not isinstance(error, CHECK_ERRORS):
                raise error
            logger.warning("Could not check %s: %s", platform, type(error).__name__)
            llm_error = error if isinstance(error, LlmError) else llm_error
            unavailable.append(platform)
        if not counts:
            raise NothingCheckedError(llm_error)
        return CompetitorCount(platforms=counts, unavailable=unavailable)

    async def _limited(self, check: Coroutine[Any, Any, int]) -> int:
        async with asyncio.timeout(PLATFORM_SECONDS):
            return await check

    async def _amazon(self, request: CountRequest) -> int:
        found: dict[str, Listing] = {}
        for page in range(1, SEARCH_PAGES + 1):
            listings = await self._page(request.search_query, page)
            if not listings:
                break
            for listing in listings:
                found.setdefault(listing.asin, listing)
        return await self._matching([Candidate(item.title) for item in found.values()], request)

    async def _page(self, query: str, page: int) -> list[Listing]:
        """Tries an unreadable page once more. A refusal is never retried."""
        for attempt in range(1, PAGE_ATTEMPTS + 1):
            try:
                html = await self._client.search_page(query, page=page)
                return await asyncio.to_thread(parse_search, html)
            except AmazonBlockedError:
                raise
            except AmazonUnavailableError:
                if attempt == PAGE_ATTEMPTS:
                    raise
                await asyncio.sleep(RETRY_DELAY_SECONDS)
        raise AssertionError("unreachable")

    @traced("worker.noon_search")
    async def _noon(self, request: CountRequest) -> int:
        unique = {item.id: item for item in request.noon_listings or []}
        candidates = [Candidate(item.title, item.brand) for item in unique.values()]
        return await self._matching(candidates, request)

    async def _matching(self, candidates: list[Candidate], request: CountRequest) -> int:
        possible = [item for item in candidates if is_possible(item, request)]
        slots = asyncio.Semaphore(BATCHES_AT_ONCE)

        async def judge(batch: list[Candidate]) -> int:
            async with slots:
                return await self._judge(batch, request)

        batches = [possible[i : i + BATCH_SIZE] for i in range(0, len(possible), BATCH_SIZE)]
        return sum(await asyncio.gather(*(judge(batch) for batch in batches)))

    async def _judge(self, batch: list[Candidate], request: CountRequest) -> int:
        data = {
            "product": request.model_dump(
                by_alias=True, include={"product_name", "product_type", "brand", "model"}
            ),
            "listings": [
                {"id": i, "title": item.title[:TITLE_CHARS], "brand": item.brand}
                for i, item in enumerate(batch)
            ],
        }
        matches = await self._llm.extract(
            system=MATCH_SYSTEM,
            user=json.dumps(data, ensure_ascii=False),
            schema=Matches,
            attempt_seconds=ATTEMPT_SECONDS,
        )
        # Ids that were not sent are ignored.
        return len({i for i in matches.matching_ids if 0 <= i < len(batch)})
