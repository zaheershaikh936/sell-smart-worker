import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.browser.client import BrowserClient, LoadedPage
from app.integrations.llm.client import LlmClient, get_llm_client
from app.modules.competitor_count import service
from app.modules.scrapping.amazon.controller import get_browser
from tests.conftest import API_KEY

URL = "/api/v1/competitor-count"
HEADERS = {"X-Internal-Api-Key": API_KEY}
REQUEST: dict[str, Any] = {
    "productName": "iphone 17",
    "productType": "mobile phone",
    "brand": "Apple",
    "model": "iPhone 17",
    "searchQuery": "iphone 17 Apple 256 GB",
    "noonListings": None,
}
TITLES = {
    "B000000001": "Apple iPhone 17 256GB Black",
    "B000000002": "Apple iPhone 17 512GB White",
    "B000000003": "Clear case for iPhone 17",
    "B000000004": "Samsung Galaxy S26 256GB",
    "B000000005": "Apple iPhone 17 256GB Renewed",
}
SEARCH = "".join(
    f'<div data-component-type="s-search-result" data-asin="{asin}"><h2>{title}</h2></div>'
    for asin, title in TITLES.items()
)


class FakeBrowser(BrowserClient):
    def __init__(self, status: int = 200) -> None:
        self.status, self.loads = status, 0

    async def load(self, url: str, *, locale: str, wait_for: str | None = None) -> LoadedPage:
        self.loads += 1
        # Every page repeats the same listings, so duplicates are exercised.
        return LoadedPage(self.status, url, SEARCH)


class FakeLlm(LlmClient):
    """Accepts every listing it is sent, and invents one more."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        listings = json.loads(user)["listings"]
        self.sent += [item["title"] for item in listings]
        return schema.model_validate({"matching_ids": [*range(len(listings)), 999]})


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "RETRY_DELAY_SECONDS", 0)


def post(app: FastAPI, browser: FakeBrowser, llm: FakeLlm, **changes: Any) -> Any:
    app.dependency_overrides[get_browser] = lambda: browser
    app.dependency_overrides[get_llm_client] = lambda: llm
    with TestClient(app) as client:
        return client.post(URL, json={**REQUEST, **changes}, headers=HEADERS)


def test_counts_variants_only_once(app: FastAPI) -> None:
    llm = FakeLlm()

    data = post(app, FakeBrowser(), llm).json()["data"]

    # Accessory, other brand, renewed, duplicates and the invented id are out.
    assert data == {
        "platforms": [{"platform": "Amazon.ae", "count": 2}],
        "unavailable": ["Noon"],
    }
    assert llm.sent == [TITLES["B000000001"], TITLES["B000000002"]]


def test_noon_listings_are_counted_once_and_zero_is_real(app: FastAPI) -> None:
    phone = {"id": "N1", "title": "iPhone 17 256GB", "brand": "Apple"}
    case = {"id": "N2", "title": "Cover for iPhone 17", "brand": None}

    two = post(app, FakeBrowser(), FakeLlm(), noonListings=[phone, phone, case]).json()
    none = post(app, FakeBrowser(), FakeLlm(), noonListings=[case]).json()

    assert two["data"]["platforms"][1] == {"platform": "Noon", "count": 1}
    assert none["data"]["platforms"][1] == {"platform": "Noon", "count": 0}
    assert none["data"]["unavailable"] == []


def test_blocked_amazon_is_unavailable_not_zero(app: FastAPI) -> None:
    browser = FakeBrowser(status=503)

    data = post(app, browser, FakeLlm(), noonListings=[]).json()["data"]

    assert data == {"platforms": [{"platform": "Noon", "count": 0}], "unavailable": ["Amazon.ae"]}
    assert browser.loads == 1


def test_nothing_checked_is_502(app: FastAPI) -> None:
    assert post(app, FakeBrowser(status=503), FakeLlm()).status_code == 502


def test_only_complete_answers_are_cached(app: FastAPI) -> None:
    browser = FakeBrowser()
    app.dependency_overrides[get_browser] = lambda: browser
    app.dependency_overrides[get_llm_client] = FakeLlm
    with TestClient(app) as client:
        for refresh in (False, False, True):
            body = {**REQUEST, "noonListings": [], "refresh": refresh}
            client.post(URL, json=body, headers=HEADERS)

    # Three pages for the first call and three for the refresh.
    assert browser.loads == 6


def test_blank_name_is_400(app: FastAPI) -> None:
    assert post(app, FakeBrowser(), FakeLlm(), productName="  ").status_code == 400


def test_missing_key_is_401(client: TestClient) -> None:
    assert client.post(URL, json=REQUEST).status_code == 401
