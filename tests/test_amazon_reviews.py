from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.integrations.browser.client import BrowserClient, BrowserError, LoadedPage
from app.modules.scrapping.amazon import service
from app.modules.scrapping.amazon.controller import get_browser
from tests.conftest import API_KEY

URL = "/api/v1/scrapping/amazon/reviews/B000000001"
HEADERS = {"X-Internal-Api-Key": API_KEY}
HTML = (Path(__file__).parent / "fixtures" / "amazon_product.html").read_text()
NO_REVIEWS = HTML.split("<div data-hook")[0]
AMAZON = "https://www.amazon.ae/dp/B000000001"


class FakeBrowser(BrowserClient):
    """Stands in for Chromium. Tests never call Amazon."""

    def __init__(self, *pages: LoadedPage | None) -> None:
        self.pages, self.loads = list(pages), 0

    async def load(self, url: str, *, locale: str, wait_for: str | None = None) -> LoadedPage:
        page = self.pages[min(self.loads, len(self.pages) - 1)]
        self.loads += 1
        if page is None:
            raise BrowserError("timeout")
        return page


def page(html: str = HTML, status: int = 200, url: str = AMAZON) -> LoadedPage:
    return LoadedPage(status, url, html)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "RETRY_DELAY_SECONDS", 0)


def get(app: FastAPI, browser: FakeBrowser, times: int = 1) -> Any:
    app.dependency_overrides[get_browser] = lambda: browser
    with TestClient(app) as client:
        for _ in range(times):
            response = client.get(URL, headers=HEADERS)
    return response


def test_reads_ratings_and_reviews(app: FastAPI) -> None:
    data = get(app, FakeBrowser(page())).json()["data"]

    assert (data["rating"], data["ratingCount"]) == (4.5, 2191)
    assert data["ratingBreakdown"] == [{"stars": 5, "percent": 77}, {"stars": 1, "percent": 4}]
    first, second = data["reviews"]
    assert first == {
        "id": "R1",
        "author": "Sam",
        "rating": 5.0,
        "title": "Great product",
        "body": "Works well.\nOn time.",
        "date": "2026-09-30",
        "country": "United Arab Emirates",
        "verifiedPurchase": True,
        "variant": "Color: Graphite",
        "helpfulVotes": 3,
    }
    assert (second["title"], second["rating"], second["date"]) == ("Older layout", None, None)


@pytest.mark.parametrize("first", [None, page(NO_REVIEWS), page("<html></html>")])
def test_retries_a_bad_load(app: FastAPI, first: LoadedPage | None) -> None:
    browser = FakeBrowser(first, page())

    assert len(get(app, browser).json()["data"]["reviews"]) == 2
    assert browser.loads == 2


def test_result_is_cached(app: FastAPI) -> None:
    browser = FakeBrowser(page())

    assert get(app, browser, times=2).json()["data"]["cached"] is True
    assert browser.loads == 1


def test_missing_reviews_are_said_and_not_cached(app: FastAPI) -> None:
    browser = FakeBrowser(page(NO_REVIEWS))

    response = get(app, browser, times=2)

    assert response.json()["message"] == "Ratings fetched; Amazon showed no reviews"
    assert browser.loads == 6


@pytest.mark.parametrize(
    ("reply", "status", "loads"),
    [
        (page(status=404), 404, 1),
        (page(status=503), 502, 1),
        (page(url="https://www.amazon.ae/ap/signin"), 502, 1),
        (page('<form action="/errors/validateCaptcha"></form>'), 502, 1),
        (None, 502, 3),
    ],
)
def test_failures(app: FastAPI, reply: LoadedPage | None, status: int, loads: int) -> None:
    browser = FakeBrowser(reply)

    response = get(app, browser)

    assert (response.status_code, response.json()["success"]) == (status, False)
    # A refusal is not retried.
    assert browser.loads == loads


def test_input_and_key_are_checked(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
    assert client.get(URL[:-4], headers=HEADERS).status_code == 400
