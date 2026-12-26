"""Loads Amazon UAE pages. The only code that talks to Amazon."""

from urllib.parse import urlencode, urlsplit

from app.common.tracing import traced
from app.integrations.browser.client import BrowserClient, BrowserError, LoadedPage

HOST = "www.amazon.ae"
BASE_URL = f"https://{HOST}"
LOCALE = "en-AE"
REVIEW_SELECTOR = '[data-hook="review"]'
SEARCH_SELECTOR = 'div[data-component-type="s-search-result"]'
BLOCK_MARKERS = ("/errors/validateCaptcha", "api-services-support@amazon.com")
SIGN_IN_PATHS = ("/ap/", "/ax/")


class AmazonUnavailableError(Exception):
    """The page could not be loaded or read. Trying again may work."""


class AmazonBlockedError(AmazonUnavailableError):
    """Amazon refused. We do not try to get around it."""


class AmazonNotFoundError(Exception):
    """Amazon has no page for this product."""


class AmazonClient:
    def __init__(self, browser: BrowserClient) -> None:
        self._browser = browser

    async def product_page(self, asin: str) -> str:
        return await self._load(f"{BASE_URL}/dp/{asin}?language=en_AE", REVIEW_SELECTOR)

    @traced("worker.amazon_search")
    async def search_page(
        self, query: str, price_minor: tuple[int, int] | None = None, page: int = 1
    ) -> str:
        filters = {"k": query, "language": "en_AE"}
        if page > 1:
            filters["page"] = str(page)
        if price_minor:
            filters["rh"] = f"p_36:{price_minor[0]}-{price_minor[1]}"
        params = urlencode(filters)
        return await self._load(f"{BASE_URL}/s?{params}", SEARCH_SELECTOR)

    async def _load(self, url: str, wait_for: str) -> str:
        try:
            page = await self._browser.load(url, locale=LOCALE, wait_for=wait_for)
        except BrowserError as error:
            raise AmazonUnavailableError("Could not load the Amazon page") from error
        return _checked_html(page)


def _checked_html(page: LoadedPage) -> str:
    if page.status == 404:
        raise AmazonNotFoundError("Product not found on Amazon.ae")
    target = urlsplit(page.url)
    refused = (
        page.status in (403, 429, 503)
        or target.path.startswith(SIGN_IN_PATHS)
        or any(marker in page.html for marker in BLOCK_MARKERS)
    )
    if refused:
        raise AmazonBlockedError("Amazon refused the request. Try again later.")
    if page.status != 200 or target.hostname != HOST:
        raise AmazonUnavailableError("Amazon sent an unexpected page")
    return page.html
