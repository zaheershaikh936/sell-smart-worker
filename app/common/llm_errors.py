"""Turns LLM errors into HTTP errors, for any controller that uses the LLM."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException

from app.integrations.llm.client import LlmError, LlmNotConfiguredError, LlmRateLimitedError


def llm_status(error: LlmError) -> int:
    if isinstance(error, LlmNotConfiguredError):
        return 503
    return 429 if isinstance(error, LlmRateLimitedError) else 502


@contextmanager
def llm_http_errors() -> Iterator[None]:
    try:
        yield
    except LlmError as error:
        raise HTTPException(status_code=llm_status(error), detail=str(error)) from error
