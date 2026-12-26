import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.browser.client import BrowserClient, LoadedPage
from app.integrations.llm.client import LlmClient, get_llm_client
from app.modules.scrapping.amazon.competitors import service
from app.modules.scrapping.amazon.controller import get_browser
from tests.conftest import API_KEY

URL = "/api/v1/scrapping/amazon/competitors"
HEADERS = {"X-Internal-Api-Key": API_KEY}
PRODUCT = """<span id="productTitle">Acme wireless mouse</span>
<div id="corePriceDisplay_desktop_feature_div"><span class="priceToPay">AED 100.00</span></div>"""


def card(asin: str, price: int, extra: str = "") -> str:
    return f"""<div data-component-type="s-search-result" data-asin="{asin}">{extra}
    <h2>Mouse {asin}</h2><span class="a-price"><span class="a-offscreen">AED {price}.00</span>
    </span></div>"""


SPONSORED = '<span class="puis-sponsored-label-text">Sponsored</span>'
SEARCH = "".join(
    [
        card("B000000001", 100),  # the seller's own
        card("B00000000A", 110),
        card("B00000000B", 5),  # far too cheap
        card("B00000000C", 90, SPONSORED),
        card("B00000000D", 120),
        card("B00000000E", 100).replace("Mouse", "ACME Mouse"),
    ]
)


class FakeBrowser(BrowserClient):
    def __init__(self, status: int = 200) -> None:
        self.status, self.loads = status, 0

    async def load(self, url: str, *, locale: str, wait_for: str | None = None) -> LoadedPage:
        self.loads += 1
        if "B0MISSING0" in url:
            return LoadedPage(404, url, "")
        return LoadedPage(self.status, url, SEARCH if "/s?" in url else PRODUCT)


class FakeLlm(LlmClient):
    def __init__(self) -> None:
        pass

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        rivals = {"brand": "Acme", "search_words": "wireless mouse"}
        picks = {"competitor_ids": [1, 0, 1, 99]}
        return schema.model_validate(picks if "competitor_ids" in schema.model_fields else rivals)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "RETRY_DELAY_SECONDS", 0)


def events(app: FastAPI, browser: FakeBrowser, asins: list[str]) -> list[tuple[str, Any]]:
    app.dependency_overrides[get_browser] = lambda: browser
    app.dependency_overrides[get_llm_client] = FakeLlm
    with TestClient(app) as client:
        text = client.post(URL, json={"asins": asins}, headers=HEADERS).text
    found = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        found.append((fields["event"], json.loads(fields["data"])))
    return found


def test_competitors_exclude_own_brand_sponsored_and_outliers(app: FastAPI) -> None:
    (name, data), (_, summary) = events(app, FakeBrowser(), ["b000000001"])

    assert (name, data["searchQuery"]) == ("product", "wireless mouse")
    assert [item["asin"] for item in data["competitors"]] == ["B00000000D", "B00000000A"]
    assert data["competitors"][0]["price"] == {"amountMinor": 12000, "currency": "AED"}
    assert summary == {"total": 1, "succeeded": 1, "failed": 0}


def test_one_bad_asin_does_not_stop_the_rest(app: FastAPI) -> None:
    received = events(app, FakeBrowser(), ["B0MISSING0", "B000000001"])

    assert sorted(name for name, _ in received) == ["done", "failed", "product"]


def test_a_refusal_stops_further_loads(app: FastAPI) -> None:
    browser = FakeBrowser(status=503)

    received = events(app, browser, [f"B00000000{i}" for i in range(6)])

    assert received[-1][1] == {"total": 6, "succeeded": 0, "failed": 6}
    assert browser.loads <= 2


@pytest.mark.parametrize("asins", [[], ["short"], [f"B{i:09}" for i in range(21)]])
def test_bad_input_is_400(client: TestClient, asins: list[str]) -> None:
    assert client.post(URL, json={"asins": asins}, headers=HEADERS).status_code == 400
