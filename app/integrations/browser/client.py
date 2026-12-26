"""One shared headless Chromium. Any scraper can use it to load a page."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

from playwright.async_api import Browser, Error, Page, Playwright, Route, async_playwright

from app.common.tracing import traced

PAGE_TIMEOUT_MS = 45_000
ELEMENT_TIMEOUT_MS = 8_000
# Each open page costs memory, so only a few load at once.
MAX_PAGES = 2
SKIPPED_RESOURCES = {"image", "media", "font"}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
)


class BrowserError(Exception):
    """The page could not be loaded."""


@dataclass(frozen=True)
class LoadedPage:
    status: int
    url: str
    html: str


class BrowserClient:
    """Starts Chromium on first use and restarts it if it has crashed."""

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._starting = asyncio.Lock()
        self._pages = asyncio.Semaphore(MAX_PAGES)

    @traced("worker.page_load")
    async def load(self, url: str, *, locale: str, wait_for: str | None = None) -> LoadedPage:
        """Loads a page in a fresh session. `wait_for` is a selector that may
        appear late; the page is returned even if it never does."""
        async with self._pages:
            try:
                async with self._page(locale) as page:
                    response = await page.goto(url, wait_until="domcontentloaded")
                    if wait_for:
                        with suppress(Error):
                            await page.wait_for_selector(
                                wait_for, state="attached", timeout=ELEMENT_TIMEOUT_MS
                            )
                    status = response.status if response else 0
                    return LoadedPage(status, page.url, await page.content())
            except Error as error:
                # The first line only: the rest is Playwright's call log.
                raise BrowserError(error.message.splitlines()[0]) from error

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._browser = self._playwright = None

    @asynccontextmanager
    async def _page(self, locale: str) -> AsyncIterator[Page]:
        browser = await self._running()
        major = browser.version.split(".")[0]
        context = await browser.new_context(
            locale=locale, user_agent=USER_AGENT.format(major=major)
        )
        try:
            context.set_default_timeout(PAGE_TIMEOUT_MS)
            await context.route("**/*", _skip_heavy_resources)
            yield await context.new_page()
        finally:
            await context.close()

    async def _running(self) -> Browser:
        async with self._starting:
            if self._browser is None or not self._browser.is_connected():
                if self._playwright is None:
                    self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(headless=True)
            return self._browser


async def _skip_heavy_resources(route: Route) -> None:
    if route.request.resource_type in SKIPPED_RESOURCES:
        await route.abort()
    else:
        await route.continue_()
