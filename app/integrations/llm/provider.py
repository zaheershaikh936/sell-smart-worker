"""What every LLM provider offers, and the errors they all raise."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

TIMEOUT_SECONDS = 60
MAX_OUTPUT_TOKENS = 4096


class LlmError(Exception):
    """The LLM call failed or gave an unusable answer."""


class LlmNotConfiguredError(LlmError):
    pass


class LlmRateLimitedError(LlmError):
    pass


class LlmProvider(ABC):
    name: str
    can_search: bool = False

    @abstractmethod
    async def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> str:
        """A whole answer. With `json_schema`, the answer is JSON of that shape."""

    @abstractmethod
    def stream(self, system: str, user: str) -> AsyncIterator[str]:
        """A plain text answer, piece by piece."""

    async def search_web(self, system: str, user: str) -> str:
        raise LlmNotConfiguredError(f"{self.name} has no web search")

    async def close(self) -> None:
        return None
