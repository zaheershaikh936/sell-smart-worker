"""Groq: the backup for writing, and the provider that can search the web."""

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Any

import groq
from groq import AsyncGroq
from pydantic import SecretStr

from app.integrations.llm.provider import (
    MAX_OUTPUT_TOKENS,
    TIMEOUT_SECONDS,
    LlmError,
    LlmProvider,
    LlmRateLimitedError,
)

MAX_RETRIES = 0


class GroqProvider(LlmProvider):
    can_search = True

    def __init__(self, api_key: SecretStr, model: str) -> None:
        self.name = f"groq:{model}"
        self._model = model
        self._client = AsyncGroq(
            api_key=api_key.get_secret_value(), timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES
        )

    async def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> str:
        if not json_schema:
            return await self._create(system, user)
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": json_schema["title"], "strict": True, "schema": json_schema},
        }
        return await self._create(system, user, response_format=response_format)

    async def stream(self, system: str, user: str) -> AsyncIterator[str]:
        with _groq_errors():
            chunks = await self._client.chat.completions.create(
                **self._request(system, user), stream=True
            )
            async for chunk in chunks:
                if chunk.choices and (piece := chunk.choices[0].delta.content):
                    yield piece

    async def search_web(self, system: str, user: str) -> str:
        options: dict[str, Any] = {
            "tools": [{"type": "browser_search"}],
            "tool_choice": "required",
        }
        try:
            return await self._create(system, user, **options)
        except LlmError as error:
            # Browser search sometimes writes a reply Groq cannot parse.
            if not isinstance(error.__cause__, groq.BadRequestError):
                raise
            return await self._create(system, user, **options)

    async def close(self) -> None:
        await self._client.close()

    def _request(self, system: str, user: str) -> dict[str, Any]:
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "reasoning_effort": "low",
            "max_completion_tokens": MAX_OUTPUT_TOKENS,
        }

    async def _create(self, system: str, user: str, **options: Any) -> str:
        with _groq_errors():
            response = await self._client.chat.completions.create(
                **self._request(system, user), **options
            )
        content = response.choices[0].message.content
        if not content:
            raise LlmError("The LLM returned an empty answer")
        return str(content)


@contextmanager
def _groq_errors() -> Iterator[None]:
    try:
        yield
    except groq.RateLimitError as error:
        raise LlmRateLimitedError("The LLM rate limit was reached") from error
    except groq.APIError as error:
        raise LlmError(f"The LLM call failed ({type(error).__name__})") from error
