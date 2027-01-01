from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.llm.client import LlmClient, LlmError, get_llm_client
from app.modules.pricing.calculator import quoted_prices, suggest_price
from app.modules.pricing.dto import PriceMatches
from tests.conftest import API_KEY

URL = "/api/v1/pricing/suggest-price"
HEADERS = {"X-Internal-Api-Key": API_KEY}
BODY = {
    "productName": "Test Phone 256GB",
    "amazon": [{"title": "Test Phone 256GB", "price": 1000.0, "link": "ignored"}],
    "noon": [{"title": "Phone case", "price": {"amountMinor": 2000, "currency": "AED"}}],
}


class FakeLlm(LlmClient):
    """Stands in for Groq. Tests never call the real service."""

    def __init__(self, notes: str | None, matches: PriceMatches) -> None:
        self._notes = notes
        self._matches = matches

    async def search_web(self, *, system: str, user: str) -> str:
        if self._notes is None:
            raise LlmError("search failed")
        return self._notes

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        return schema.model_validate(self._matches.model_dump())


def post(app: FastAPI, llm: LlmClient, body: dict[str, Any] = BODY) -> Any:
    app.dependency_overrides[get_llm_client] = lambda: llm
    with TestClient(app) as client:
        return client.post(URL, json=body, headers=HEADERS)


@pytest.mark.parametrize(
    ("notes", "web", "expected"),
    [("Shop - AED 900", [900.0], 891.0), ("nothing", [1.0], 990.0), (None, [], 990.0)],
)
def test_suggested_price(
    app: FastAPI, notes: str | None, web: list[float], expected: float
) -> None:
    llm = FakeLlm(notes, PriceMatches(matching_listing_ids=[0, 99], web_prices_aed=web))

    response = post(app, llm)

    assert response.json()["data"] == expected


def test_nothing_comparable_is_404(app: FastAPI) -> None:
    llm = FakeLlm("", PriceMatches(matching_listing_ids=[], web_prices_aed=[]))

    assert post(app, llm).status_code == 404


def test_confirmed_product_with_no_matching_listings_is_404(app: FastAPI) -> None:
    response = post(
        app, LlmClient([]), {"productName": "Test Phone 256GB", "exactListingsOnly": True}
    )

    assert response.status_code == 404


def test_confirmed_product_uses_only_supplied_prices(app: FastAPI) -> None:
    response = post(
        app,
        LlmClient([]),
        {
            "productName": "Test Phone 256GB",
            "exactListingsOnly": True,
            "amazon": BODY["amazon"],
        },
    )

    assert response.json()["data"] == 990.0


def test_without_a_key_is_503(app: FastAPI) -> None:
    assert post(app, LlmClient([])).status_code == 503


def test_input_and_key_are_checked(client: TestClient) -> None:
    assert client.post(URL, json=BODY).status_code == 401
    assert client.post(URL, json={"productName": " "}, headers=HEADERS).status_code == 400


def test_maths() -> None:
    assert quoted_prices([9799.0, 5.0], "Store - AED 9,799.00") == [9799.0]
    assert suggest_price([100.0, 1000.0, 1100.0], 0) == 1000.0
    assert suggest_price([], 1) is None
