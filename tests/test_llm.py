import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, SecretStr

from app.integrations.llm import gemini_provider
from app.integrations.llm.client import LlmClient, LlmError, LlmNotConfiguredError
from app.integrations.llm.gemini_provider import GeminiProvider
from app.integrations.llm.provider import LlmProvider

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: int


class Fake(LlmProvider):
    def __init__(self, name: str, reply: str | None, can_search: bool = False) -> None:
        self.name, self._reply, self.can_search = name, reply, can_search

    async def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> str:
        if self._reply is None:
            raise LlmError("down")
        return self._reply

    async def stream(self, system: str, user: str) -> AsyncIterator[str]:
        yield await self.generate(system, user)

    async def search_web(self, system: str, user: str) -> str:
        return await self.generate(system, user)


async def test_backup_is_used_when_the_main_provider_fails() -> None:
    llm = LlmClient([Fake("main", None), Fake("backup", "ok")])

    assert await llm.complete(system="s", user="u") == "ok"
    assert [piece async for piece in llm.stream(system="s", user="u")] == ["ok"]


async def test_backup_is_used_for_an_unusable_answer() -> None:
    llm = LlmClient([Fake("main", "not json"), Fake("backup", '{"value": 2}')])

    assert (await llm.extract(system="s", user="u", schema=Answer)).value == 2


async def test_search_uses_only_providers_that_can_search() -> None:
    llm = LlmClient([Fake("main", "guess"), Fake("searcher", "found", can_search=True)])

    assert await llm.search_web(system="s", user="u") == "found"


async def test_no_provider() -> None:
    with pytest.raises(LlmNotConfiguredError):
        await LlmClient([]).complete(system="s", user="u")


def gemini(status: int, body: str) -> GeminiProvider:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path.startswith("/v1beta/models/model:")
        return httpx.Response(status, text=body)

    transport = httpx.MockTransport(handle)
    return GeminiProvider(SecretStr("key"), "model", transport)


def reply(text: str) -> str:
    return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]})


async def test_gemini_reads_answers_and_streams() -> None:
    events = f"data: {reply('He')}\n\ndata: {reply('llo')}\n\n"

    assert await gemini(200, reply("Hello")).generate("s", "u") == "Hello"
    assert [piece async for piece in gemini(200, events).stream("s", "u")] == ["He", "llo"]


@pytest.mark.parametrize(("status", "body"), [(429, ""), (500, ""), (200, "{}")])
async def test_gemini_failures_raise_llm_errors(status: int, body: str) -> None:
    with pytest.raises(LlmError):
        await gemini(status, body).generate("s", "u")


async def test_gemini_retries_once_when_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gemini_provider, "RETRY_DELAY_SECONDS", 0)
    replies = [httpx.Response(503), httpx.Response(200, text=reply("ok"))]
    transport = httpx.MockTransport(lambda _: replies.pop(0))

    assert await GeminiProvider(SecretStr("key"), "model", transport).generate("s", "u") == "ok"
