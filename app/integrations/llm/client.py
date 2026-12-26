"""The one way to call the LLM. Reuse it from any module through `LlmDep`.

    text = await llm.complete(system="...", user="...")
    async for piece in llm.stream(system="...", user="..."): ...
    notes = await llm.search_web(system="...", user="...")
    result = await llm.extract(system="...", user="...", schema=MyModel)

Providers are tried in order: the next one is used when a call fails. To add one,
subclass `LlmProvider` and list it in `build_llm_client`.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from pydantic import BaseModel, ValidationError

from app.config.settings import Settings
from app.integrations.llm.gemini_provider import GeminiProvider
from app.integrations.llm.groq_provider import GroqProvider
from app.integrations.llm.provider import (
    LlmError,
    LlmNotConfiguredError,
    LlmProvider,
    LlmRateLimitedError,
)

__all__ = [
    "LlmClient",
    "LlmDep",
    "LlmError",
    "LlmNotConfiguredError",
    "LlmRateLimitedError",
    "build_llm_client",
    "get_llm_client",
]

logger = logging.getLogger(__name__)


class LlmClient:
    def __init__(self, providers: list[LlmProvider]) -> None:
        self._providers = providers

    async def complete(self, *, system: str, user: str) -> str:
        """A plain text answer."""
        return await self._first(self._providers, lambda p: p.generate(system, user))

    async def search_web(self, *, system: str, user: str) -> str:
        """A text answer based on a web search."""
        searchers = [p for p in self._providers if p.can_search]
        return await self._first(searchers, lambda p: p.search_web(system, user))

    async def extract[T: BaseModel](
        self, *, system: str, user: str, schema: type[T], attempt_seconds: float | None = None
    ) -> T:
        """An answer that matches `schema`. Its fields need no defaults and
        it must set `extra="forbid"` (Groq strict mode). With `attempt_seconds`,
        a slower provider is given up on and the next one is tried."""

        async def call(provider: LlmProvider) -> T:
            try:
                async with asyncio.timeout(attempt_seconds):
                    content = await provider.generate(system, user, schema.model_json_schema())
            except TimeoutError as error:
                raise LlmError("The LLM call took too long") from error
            try:
                return schema.model_validate_json(content)
            except ValidationError as error:
                raise LlmError("The LLM answer did not match the expected shape") from error

        return await self._first(self._providers, call)

    async def stream(self, *, system: str, user: str) -> AsyncIterator[str]:
        """A plain text answer, piece by piece as it is written."""
        failure: LlmError = LlmNotConfiguredError("No LLM API key is set")
        for provider in self._providers:
            started = False
            try:
                async for piece in provider.stream(system, user):
                    started = True
                    yield piece
                return
            except LlmError as error:
                # Text already sent cannot be taken back, so no switching now.
                if started:
                    raise
                failure = _failed(provider, error)
        raise failure

    async def close(self) -> None:
        for provider in self._providers:
            await provider.close()

    async def _first[T](
        self, providers: list[LlmProvider], call: Callable[[LlmProvider], Awaitable[T]]
    ) -> T:
        failure: LlmError = LlmNotConfiguredError("No LLM API key is set")
        for provider in providers:
            try:
                return await call(provider)
            except LlmError as error:
                failure = _failed(provider, error)
        raise failure


def _failed(provider: LlmProvider, error: LlmError) -> LlmError:
    logger.warning("LLM provider %s failed: %s", provider.name, error)
    return error


def build_llm_client(settings: Settings) -> LlmClient:
    """Gemini models first, then Groq models. A provider without a key is left out."""
    providers: list[LlmProvider] = []
    if settings.gemini_api_key:
        for model in (settings.gemini_model, settings.gemini_backup_model):
            providers.append(GeminiProvider(settings.gemini_api_key, model))
    if settings.groq_api_key:
        for model in (settings.groq_model, settings.groq_backup_model):
            providers.append(GroqProvider(settings.groq_api_key, model))
    return LlmClient(providers)


def get_llm_client(request: Request) -> LlmClient:
    client: LlmClient = request.app.state.llm
    return client


LlmDep = Annotated[LlmClient, Depends(get_llm_client)]
