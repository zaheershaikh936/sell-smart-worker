"""Google Gemini over its REST API. No web search: it is not on the free tier."""

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
from pydantic import SecretStr

from app.integrations.llm.provider import (
    TIMEOUT_SECONDS,
    LlmError,
    LlmProvider,
    LlmRateLimitedError,
)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models/"
# Gemini counts its thinking as output, so it gets more room.
MAX_OUTPUT_TOKENS = 8192
# "Overloaded" is usually brief, so it is worth one more try.
BUSY_STATUS = 503
RETRY_DELAY_SECONDS = 2.0


class GeminiProvider(LlmProvider):
    def __init__(
        self, api_key: SecretStr, model: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.name = f"gemini:{model}"
        self._model = model
        # The key goes in a header so that it never appears in a logged URL.
        self._http = httpx.AsyncClient(
            headers={"x-goog-api-key": api_key.get_secret_value()},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    async def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> str:
        body = _body(system, user)
        if json_schema:
            body["generationConfig"] |= {
                "responseMimeType": "application/json",
                "responseJsonSchema": json_schema,
            }
        with _gemini_errors():
            response = await self._http.post(self._url("generateContent"), json=body)
            if response.status_code == BUSY_STATUS:
                await asyncio.sleep(RETRY_DELAY_SECONDS)
                response = await self._http.post(self._url("generateContent"), json=body)
            _check(response.status_code)
            text = _text(response.json())
        if not text:
            raise LlmError("The LLM returned an empty answer")
        return text

    async def stream(self, system: str, user: str) -> AsyncIterator[str]:
        url = self._url("streamGenerateContent?alt=sse")
        with _gemini_errors():
            async with self._http.stream("POST", url, json=_body(system, user)) as response:
                _check(response.status_code)
                async for line in response.aiter_lines():
                    if line.startswith("data: ") and (text := _text(json.loads(line[6:]))):
                        yield text

    def _url(self, action: str) -> str:
        # Always absolute: httpx reads "model:action" alone as a URL with a scheme.
        return f"{BASE_URL}{self._model}:{action}"

    async def close(self) -> None:
        await self._http.aclose()


def _body(system: str, user: str) -> dict[str, Any]:
    return {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS},
    }


def _check(status: int) -> None:
    if status == 429:
        raise LlmRateLimitedError("The LLM rate limit was reached")
    if status != 200:
        raise LlmError(f"The LLM call failed (HTTP {status})")


def _text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or [{}]
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


@contextmanager
def _gemini_errors() -> Iterator[None]:
    try:
        yield
    except (httpx.HTTPError, ValueError) as error:
        raise LlmError(f"The LLM call failed ({type(error).__name__})") from error
