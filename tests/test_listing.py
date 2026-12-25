import json
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.integrations.llm.client import LlmClient, LlmError, get_llm_client
from app.modules.listing.prompts import research_prompt, write_prompt
from tests.conftest import API_KEY

URL = "/api/v1/listing/suggest"
HEADERS = {"X-Internal-Api-Key": API_KEY}
BODY = {"productName": "Acme Phone 256GB"}
TITLE = "Acme Phone 256GB with 6.1 inch display, 8GB memory and dual camera system"
DESCRIPTION = "Acme Phone 256GB.\n\nKey features\n- " + "Confirmed detail. " * 50
TAGS = ["#Acme Phone", "256gb", "a", "b", "c", "d", "e", "f"]
TITLES = ["SHORT", TITLE, "Acme Phone"]


def lines(titles: list[str] = TITLES) -> str:
    items: list[dict[str, Any]] = [{"type": "title", "text": t} for t in titles]
    items += [{"type": "description", "text": t} for t in ("Short", DESCRIPTION, "Phone")]
    items += [{"type": "tags", "tags": t} for t in (["x"], TAGS, ["y"])]
    return "Here you go:\n" + "\n".join(json.dumps(item) for item in items)


class FakeLlm(LlmClient):
    def __init__(self, text: str | None) -> None:
        self._text = text

    async def search_web(self, *, system: str, user: str) -> str:
        if self._text is None:
            raise LlmError("search failed")
        return "notes"

    async def stream(self, *, system: str, user: str) -> AsyncIterator[str]:
        text = self._text or ""
        for start in range(0, len(text), 7):
            yield text[start : start + 7]


def post(app: FastAPI, text: str | None, body: dict[str, Any] = BODY) -> Any:
    app.dependency_overrides[get_llm_client] = lambda: FakeLlm(text)
    with TestClient(app) as client:
        return client.post(URL, json=body, headers=HEADERS)


def events(app: FastAPI, text: str | None, body: dict[str, Any] = BODY) -> list[tuple[str, Any]]:
    found = []
    for block in post(app, text, body).text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        found.append((fields["event"], json.loads(fields["data"])))
    return found


def test_suggestions_are_streamed_then_ranked(app: FastAPI) -> None:
    received = events(app, lines())

    names = [name for name, _ in received]
    expected = ["status"] * 2 + ["title"] * 3 + ["description"] * 3 + ["tags"] * 3 + ["done"]
    assert names == expected
    assert received[2][1] == {"index": 0, "text": "SHORT"}
    data = received[-1][1]["data"]
    assert (data["titles"][0], data["descriptions"][0]) == (TITLE, DESCRIPTION.strip())
    assert (data["tags"][0][0], data["score"]) == ("acme phone", 100)


def test_images_are_checked_when_counted(app: FastAPI) -> None:
    data = events(app, lines(), {**BODY, "imageCount": 0})[-1][1]["data"]

    assert data["checks"][-1] == {"label": "Images Good", "ok": False}
    assert data["score"] == 75


@pytest.mark.parametrize("text", [None, lines([TITLE])])
def test_failure_is_an_error_event(app: FastAPI, text: str | None) -> None:
    name, data = events(app, text)[-1]

    assert (name, data["status"], data["success"]) == ("error", 502, False)


def test_bad_input_is_a_normal_400(app: FastAPI) -> None:
    assert post(app, lines(), {"productName": " "}).status_code == 400


def test_prompts_carry_the_current_date() -> None:
    today = date(2031, 5, 4)

    assert "2031-05-04" in research_prompt(today)
    assert "2031" in write_prompt(today)
