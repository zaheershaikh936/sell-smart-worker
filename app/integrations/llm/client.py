"""The one way to call the LLM. Reuse it from any module through `LlmDep`.

text = await llm.complete(system="...", user="...")
async for piece in llm.stream(system="...", user="..."): ...
notes = await llm.search_web(system="...", user="...")
result = await llm.extract(system="...", user="...", schema=MyModel)
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

import groq
from fastapi import Depends, Request
from groq import AsyncGroq
from pydantic import BaseModel, SecretStr, ValidationError

TIMEOUT_SECONDS = 60
MAX_RETRIES = 1
MAX_OUTPUT_TOKENS = 4096


class LlmError(Exception):
    """The LLM call failed or gave an unusable answer."""


class LlmNotConfiguredError(LlmError):
    pass


class LlmRateLimitedError(LlmError):
    pass


class LlmClient:
    def __init__(
        self, api_key: SecretStr | None, model: str, client: AsyncGroq | None = None
    ) -> None:
        self._model = model
        self._client = client
        if client is None and api_key:
            self._client = AsyncGroq(
                api_key=api_key.get_secret_value(),
                timeout=TIMEOUT_SECONDS,
                max_retries=MAX_RETRIES,
            )

    async def complete(self, *, system: str, user: str) -> str:
        """A plain text answer."""
        return await self._create(system, user)

    async def stream(self, *, system: str, user: str) -> AsyncIterator[str]:
        """A plain text answer, piece by piece as it is written."""
        client = self._require_client()
        with _llm_errors():
            chunks = await client.chat.completions.create(
                **self._request(system, user), stream=True
            )
            async for chunk in chunks:
                if chunk.choices and (piece := chunk.choices[0].delta.content):
                    yield piece

    async def search_web(self, *, system: str, user: str) -> str:
        """A text answer based on Groq's built-in browser search."""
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

    async def extract[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> T:
        """An answer that matches `schema`. Its fields need no defaults and
        it must set `extra="forbid"` (Groq strict mode)."""
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": schema.model_json_schema(),
            },
        }
        content = await self._create(system, user, response_format=response_format)
        try:
            return schema.model_validate_json(content)
        except ValidationError as error:
            raise LlmError("The LLM answer did not match the expected shape") from error

    async def close(self) -> None:
        if self._client:
            await self._client.close()

    def _require_client(self) -> AsyncGroq:
        if self._client is None:
            raise LlmNotConfiguredError("GROQ_API_KEY is not set")
        return self._client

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
        client = self._require_client()
        with _llm_errors():
            response = await client.chat.completions.create(
                **self._request(system, user), **options
            )
        content = response.choices[0].message.content
        if not content:
            raise LlmError("The LLM returned an empty answer")
        return str(content)


@contextmanager
def _llm_errors() -> Iterator[None]:
    try:
        yield
    except groq.RateLimitError as error:
        raise LlmRateLimitedError("The LLM rate limit was reached") from error
    except groq.APIError as error:
        raise LlmError(f"The LLM call failed ({type(error).__name__})") from error


def get_llm_client(request: Request) -> LlmClient:
    client: LlmClient = request.app.state.llm
    return client


LlmDep = Annotated[LlmClient, Depends(get_llm_client)]
