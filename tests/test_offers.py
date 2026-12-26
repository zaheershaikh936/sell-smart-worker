from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.llm.client import LlmClient, get_llm_client
from tests.conftest import API_KEY

URL = "/api/v1/offers/suggest"
HEADERS = {"X-Internal-Api-Key": API_KEY}
BODY = {
    "productName": "Test Phone",
    "priceAed": None,
    "minOffersPerFestival": 2,
    "festivals": [{"name": "Eid", "startDate": "2027-03-10", "endDate": "2027-03-12"}],
    "offerTypes": [
        {"id": "deal", "platform": "A", "name": "Deal", "rule": "r", "discount": None},
        {
            "id": "voucher",
            "platform": "B",
            "name": "Voucher",
            "rule": "r",
            "discount": {"min": 1, "max": 50},
        },
    ],
}


def offer(kind: str, percent: float | None, best: bool = False) -> dict[str, Any]:
    return {
        "offerType": kind,
        "title": "t",
        "tag": "g",
        "description": "d",
        "discountPercent": percent,
        "isBest": best,
    }


class FakeLlm(LlmClient):
    def __init__(self, offers: list[dict[str, Any]]) -> None:
        self._offers = offers

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        return schema.model_validate({"festivals": [{"name": "Eid", "offers": self._offers}]})


def post(app: FastAPI, offers: list[dict[str, Any]], body: dict[str, Any] = BODY) -> Any:
    app.dependency_overrides[get_llm_client] = lambda: FakeLlm(offers)
    with TestClient(app) as client:
        return client.post(URL, json=body, headers=HEADERS)


def test_offers_follow_the_rules(app: FastAPI) -> None:
    offers = [offer("deal", 20), offer("voucher", 80, True), offer("made-up", 5)]

    data = post(app, offers).json()["data"]["festivals"][0]["offers"]

    assert [(o["offerType"], o["discountPercent"], o["isBest"]) for o in data] == [
        ("deal", None, False),
        ("voucher", 50, True),
    ]


def test_too_few_usable_offers_is_502(app: FastAPI) -> None:
    assert post(app, [offer("deal", None)]).status_code == 502


def test_bad_input_is_400(app: FastAPI) -> None:
    assert post(app, [], {**BODY, "festivals": []}).status_code == 400
