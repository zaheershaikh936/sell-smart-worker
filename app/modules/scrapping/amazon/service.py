import asyncio
import logging

from app.common.cache import ResultCache
from app.common.tracing import traced
from app.integrations.amazon.client import (
    AmazonBlockedError,
    AmazonClient,
    AmazonUnavailableError,
)
from app.modules.scrapping.amazon.dto import ProductReviews
from app.modules.scrapping.amazon.parser import parse_reviews

ATTEMPTS = 3
RETRY_DELAY_SECONDS = 3.0

logger = logging.getLogger(__name__)


class AmazonReviewService:
    def __init__(self, client: AmazonClient, cache: ResultCache[ProductReviews]) -> None:
        self._client = client
        self._cache = cache

    @traced("worker.review_collection")
    async def reviews(self, asin: str, refresh: bool = False) -> ProductReviews:
        if not refresh and (saved := self._cache.get(asin)):
            return saved
        result = await self._load(asin)
        # A page without its reviews is not worth keeping.
        if not _reviews_missing(result):
            self._cache.put(asin, result)
        return result

    async def _load(self, asin: str) -> ProductReviews:
        """Tries again when a page fails or arrives without its reviews, which
        Amazon sometimes does. A refusal is never retried."""
        best: ProductReviews | None = None
        failure: AmazonUnavailableError | None = None
        for attempt in range(ATTEMPTS):
            if attempt:
                await asyncio.sleep(RETRY_DELAY_SECONDS)
            try:
                html = await self._client.product_page(asin)
                best = await asyncio.to_thread(parse_reviews, html, asin)
            except AmazonBlockedError:
                if best:
                    break
                raise
            except AmazonUnavailableError as error:
                logger.warning("Amazon attempt %s for %s failed: %s", attempt + 1, asin, error)
                failure = error
                continue
            if not _reviews_missing(best):
                break
        if best:
            return best
        raise failure or AmazonUnavailableError("Could not load the Amazon page")


def _reviews_missing(result: ProductReviews) -> bool:
    return bool(result.rating_count) and not result.reviews
