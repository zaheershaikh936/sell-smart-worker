from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.llm.client import LlmClient, LlmError, get_llm_client
from tests.conftest import API_KEY

URL = "/api/v1/identity/extract"
HEADERS = {"X-Internal-Api-Key": API_KEY}
SPRAY = (
    "Bare Anatomy Nature x Science Rosemary Water Spray with Rice Water for Hair, "
    "100% Natural, Non-Greasy, 200 ml"
)
SPRAY_IDENTITY: dict[str, Any] = {
    "brand": "Bare Anatomy",
    "productLine": "Nature x Science",
    "model": None,
    "productType": "water spray",
    "specs": ["200 ml"],
    "keywords": ["rosemary", "rice water", "hair"],
    "searchQuery": "Bare Anatomy Rosemary Water Spray 200 ml",
}
MACBOOK = "apple macbook pro m5 1 tb 24 gb"
MACBOOK_IDENTITY: dict[str, Any] = {
    "brand": "apple",
    "productLine": "macbook pro",
    "model": None,
    "productType": "laptop",
    "specs": ["m5", "1 tb", "24 gb"],
    "keywords": [],
    "searchQuery": "apple macbook pro m5 1tb 24gb",
}


class FakeLlm(LlmClient):
    def __init__(self, answer: dict[str, Any] | None) -> None:
        self._answer = answer

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        if self._answer is None:
            raise LlmError("down")
        return schema.model_validate(self._answer)


def post(app: FastAPI, answer: dict[str, Any] | None, name: str) -> Any:
    app.dependency_overrides[get_llm_client] = lambda: FakeLlm(answer)
    with TestClient(app) as client:
        return client.post(URL, json={"productName": name}, headers=HEADERS)


@pytest.mark.parametrize(
    ("name", "identity"), [(SPRAY, SPRAY_IDENTITY), (MACBOOK, MACBOOK_IDENTITY)]
)
def test_examples(app: FastAPI, name: str, identity: dict[str, Any]) -> None:
    data = post(app, identity, name).json()["data"]

    # Values come back spelled as the name spells them.
    assert {**data, "keywords": [word.lower() for word in data["keywords"]]} == identity


def test_invented_values_are_dropped(app: FastAPI) -> None:
    answer = {
        **MACBOOK_IDENTITY,
        "brand": "Dell",
        "model": "A3112",
        "specs": ["1TB", "512 gb"],
        "searchQuery": "Apple MacBook Pro silver 1tb",
    }

    data = post(app, answer, MACBOOK).json()["data"]

    assert (data["brand"], data["model"], data["specs"]) == (None, None, ["1 tb"])
    assert data["searchQuery"] == "Apple MacBook Pro 1tb"


@pytest.mark.parametrize("name", ["   ", "a", "x" * 501])
def test_bad_name_is_400(app: FastAPI, name: str) -> None:
    assert post(app, SPRAY_IDENTITY, name).status_code == 400


def test_missing_key_is_401(client: TestClient) -> None:
    assert client.post(URL, json={"productName": MACBOOK}).status_code == 401


def test_llm_failure_is_502(app: FastAPI) -> None:
    assert post(app, None, MACBOOK).status_code == 502
