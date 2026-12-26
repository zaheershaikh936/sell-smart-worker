import asyncio
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.integrations.llm.client import LlmClient, LlmError, get_llm_client
from app.integrations.llm.provider import LlmProvider
from tests.conftest import API_KEY

URL = "/api/v1/product-form/questions"
HEADERS = {"X-Internal-Api-Key": API_KEY}
NOTES = "Apple sells the iPhone 17 with 256GB or 512 GB, in Black, White and Sage."


def field(key: str, role: str = "spec", **changes: Any) -> dict[str, Any]:
    return {
        "key": key,
        "label": key.title(),
        "role": role,
        "type": "text",
        "options": [],
        "unit": None,
        "required": True,
        "value": None,
        **changes,
    }


def form(product_type: str, *fields: dict[str, Any]) -> dict[str, Any]:
    return {"category": "Electronics", "productType": product_type, "fields": list(fields)}


PHONE = form(
    "mobile phone",
    field("brand", "brand", value="Apple"),
    field("model", "model", value="iphone 17"),
    field("Storage", type="select", options=["256 GB", "512 GB", "1 TB"]),
)


class FakeLlm(LlmClient):
    def __init__(self, answer: dict[str, Any] | None, notes: str | None = NOTES) -> None:
        self.answer, self.notes, self.searches = answer, notes, 0

    async def search_web(self, *, system: str, user: str) -> str:
        self.searches += 1
        if self.notes is None:
            raise LlmError("no search")
        return self.notes

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        if self.answer is None:
            raise LlmError("down")
        return schema.model_validate(self.answer)


def post(app: FastAPI, llm: FakeLlm, *names: str) -> list[Any]:
    app.dependency_overrides[get_llm_client] = lambda: llm
    with TestClient(app) as client:
        return [client.post(URL, json={"productName": name}, headers=HEADERS) for name in names]


def test_phone(app: FastAPI) -> None:
    data = post(app, FakeLlm(PHONE), "Apple iPhone 17")[0].json()["data"]

    assert (data["category"], data["productType"]) == ("electronics", "mobile phone")
    brand, model, storage = data["fields"]
    assert (brand["value"], model["value"]) == ("Apple", "iPhone 17")
    # 1 TB is not in the search notes.
    assert (storage["key"], storage["options"]) == ("storage", ["256 GB", "512 GB"])


def test_toy_gets_a_brand_and_keeps_the_limits(app: FastAPI) -> None:
    fields = [field(key) for key in ("set_name", "age_group", "price", "a", "b", "c", "d", "e")]
    toy = form("building toy", *fields)

    data = post(app, FakeLlm(toy), "lego car")[0].json()["data"]

    keys = [item["key"] for item in data["fields"]]
    assert keys == ["brand", "set_name", "age_group", "a", "b", "c", "d", "e"]
    assert sum(item["required"] for item in data["fields"]) == 4


def test_invented_value_is_dropped(app: FastAPI) -> None:
    invented = form("phone", *PHONE["fields"][:2], field("color", "keyword", value="Black"))

    data = post(app, FakeLlm(invented), "iphone 17")[0].json()["data"]

    assert [item["value"] for item in data["fields"]] == [None, "iphone 17", None]


def test_search_failure_gives_text_fields_and_is_not_cached(app: FastAPI) -> None:
    llm = FakeLlm(PHONE, notes=None)

    first, _ = post(app, llm, "iphone", "iphone")

    assert {item["type"] for item in first.json()["data"]["fields"]} == {"text"}
    assert all(not item["options"] for item in first.json()["data"]["fields"])
    assert llm.searches == 2


def test_same_name_is_answered_from_cache(app: FastAPI) -> None:
    llm = FakeLlm(PHONE)

    first, second = post(app, llm, "Apple iPhone 17", "  apple   IPHONE 17 ")

    assert llm.searches == 1
    assert second.json()["data"]["fields"][2] == first.json()["data"]["fields"][2]
    assert second.json()["data"]["fields"][0]["value"] == "apple"


@pytest.mark.parametrize("name", ["   ", "a", "x" * 201])
def test_bad_name_is_400(app: FastAPI, name: str) -> None:
    assert post(app, FakeLlm(PHONE), name)[0].status_code == 400


def test_missing_key_is_401(client: TestClient) -> None:
    assert client.post(URL, json={"productName": "iphone"}).status_code == 401


def test_llm_failure_is_502(app: FastAPI) -> None:
    assert post(app, FakeLlm(None), "iphone")[0].status_code == 502


class SlowProvider(LlmProvider):
    name = "slow"

    async def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> str:
        await asyncio.sleep(5)
        return "{}"

    def stream(self, system: str, user: str) -> Any:
        raise NotImplementedError


class Empty(BaseModel):
    pass


def test_slow_model_is_given_up_on() -> None:
    client = LlmClient([SlowProvider()])

    with pytest.raises(LlmError):
        asyncio.run(client.extract(system="", user="", schema=Empty, attempt_seconds=0.01))
